"""Exercise the HTTP frontend, Flask and MySQL using the same seeded fixture."""

import argparse
import json
import math
import os
import platform
import random
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import requests
from flask import has_request_context, request
from sqlalchemy import event, insert
from werkzeug.security import generate_password_hash

from local_mysql import ROOT, database_environment, free_port, isolated_mysql


SEED = 20261207
USERS = 20
ITEMS = 1000
EVENTS = 10000
PASSWORD = 'CampusLoad-fixture-123'


def seed(app):
    from campus_market.models import Item, User, UserEvent
    from campus_market.recommendation.service import train

    titles = ('同济高等数学教材', '蓝牙耳机', '台灯', '羽毛球拍', '尤克里里', '宿舍收纳')
    anchor = datetime(2026, 11, 30, 3)
    digest = generate_password_hash(PASSWORD)
    generator = random.Random(SEED)
    with app.extensions['session_factory']() as db:
        db.execute(insert(User), [
            dict(id=i + 1, username=f'load_user_{i}', nickname=f'压测账号{i}',
                 campus_id=1, password_hash=digest, role='student', interests=[i % 6 + 1])
            for i in range(USERS + 1)
        ])
        db.execute(insert(Item), [
            dict(id=i, seller_id=1, category_id=(i - 1) % 6 + 1, campus_id=1,
                 title=f'{titles[(i - 1) % 6]} {i:04d}',
                 description='校园二手物品压力测试数据，保存完好，图书馆公共地点面交。',
                 price=15 + (i % 80), condition='轻微使用', meetup_location='图书馆门口',
                 audit_status='approved', created_at=anchor - timedelta(seconds=ITEMS - i + 60))
            for i in range(1, ITEMS + 1)
        ])
        db.execute(insert(UserEvent), [
            dict(user_id=i % USERS + 2, item_id=generator.randrange(1, ITEMS + 1),
                 event_type='favorite' if i % 3 == 0 else 'view', event_key=f'load:{i}',
                 created_at=anchor - timedelta(seconds=EVENTS - i + 10))
            for i in range(EVENTS)
        ])
        db.commit()
        return train(db, app.config['MODEL_DIR'])


def exercise(base, seconds, warmup):
    launch = threading.Barrier(USERS, timeout=30)
    start_at = time.monotonic() + 5
    start_measure = start_at + warmup
    stop_at = start_measure + seconds

    def worker(slot):
        latencies = defaultdict(list)
        statuses = Counter()
        failures = Counter()
        randomizer = random.Random(SEED + slot)
        with requests.Session() as session:
            session.trust_env = False
            signed_in = session.post(f'{base}/api/v1/auth/login',
                                     json={'username': f'load_user_{slot+1}', 'password': PASSWORD}, timeout=10)
            signed_in.raise_for_status()
            session.headers.update({'X-CSRF-Token': signed_in.json()['data']['csrf_token']})
            launch.wait()
            time.sleep(max(0, start_at - time.monotonic()))
            from campus_market.models import now
            meetup = (now() + timedelta(hours=4)).isoformat() + 'Z'
            while time.monotonic() < stop_at:
                fraction = randomizer.random()
                name, path = ('listing', '/items') if fraction < .45 else (
                    ('search', '/items?q=高数%20同济') if fraction < .70 else (
                    ('recommendation', '/recommendations?limit=8') if fraction < .95 else ('reservation', '/orders')))
                started = time.monotonic()
                succeeded = False
                status = 'request_error'
                try:
                    if name == 'reservation':
                        response = session.post(base + '/api/v1' + path, json={
                            'item_id': slot + 1, 'meetup_location': '图书馆门口', 'meetup_at': meetup,
                        }, headers={'Idempotency-Key': uuid4().hex}, timeout=10)
                        status = str(response.status_code)
                        if response.status_code == 201:
                            identifier = response.json()['data']['id']
                            release = session.post(f'{base}/api/v1/orders/{identifier}/cancel',
                                                   json={'reason': '结束压力测试预约'}, timeout=10)
                            status += '/' + str(release.status_code)
                            succeeded = release.status_code == 200
                    else:
                        response = session.get(base + '/api/v1' + path, timeout=10)
                        status = str(response.status_code)
                        payload = response.json() if response.status_code == 200 else {}
                        succeeded = response.status_code == 200 and isinstance(payload.get('data'), list)
                except (requests.RequestException, ValueError, KeyError):
                    pass
                elapsed = time.monotonic() - started
                if started >= start_measure:
                    latencies[name].append(elapsed)
                    statuses[(name, status)] += 1
                    if not succeeded:
                        failures[name] += 1
        return latencies, statuses, failures

    latency, statuses, failures = defaultdict(list), Counter(), Counter()
    cpu_started = time.process_time()
    with ThreadPoolExecutor(max_workers=USERS) as pool:
        for worker_latencies, worker_statuses, worker_failures in pool.map(worker, range(USERS)):
            for name, values in worker_latencies.items():
                latency[name].extend(values)
            statuses.update(worker_statuses)
            failures.update(worker_failures)

    def quantile(values, fraction):
        return round(sorted(values)[math.ceil(len(values) * fraction) - 1], 4)

    by_endpoint = {name: {'count': len(times), 'failures': failures[name],
                          'p50_seconds': quantile(times, .50), 'p95_seconds': quantile(times, .95),
                          'statuses': {status: count for (group, status), count in statuses.items() if group == name}}
                   for name, times in latency.items()}
    count = sum(len(values) for values in latency.values())
    return {'measure_seconds': seconds, 'warmup_seconds': warmup, 'total': count,
            'failures': sum(failures.values()), 'operations_per_second': round(count / seconds, 3),
            'combined_process_cpu_seconds': round(time.process_time() - cpu_started, 3),
            'error_rate': round(sum(failures.values()) / count, 6), 'endpoints': by_endpoint}


def run(source, seconds, warmup, output):
    # The read-only origin can be exercised with -B and the same isolated fixtures.
    sys.path[:0] = [str(source), str(source / 'backend')]
    from main import serve_in_pycharm
    from manage import init_database
    from campus_market.app import create_app

    work = ROOT / 'work'
    work.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix='http-load-', dir=work) as location:
        run_dir = Path(location).resolve()
        run_dir.relative_to(work.resolve())
        with isolated_mysql(run_dir / 'server') as (server, _):
            database_environment(server.set(database='campus_candidate_load'))
            back, front = free_port(), free_port()
            while front == back:
                front = free_port()
            os.environ.update(PORT=str(back), FRONTEND_PORT=str(front), RECOMMENDATION_EXPOSURES='false')
            init_database()
            app = create_app({'UPLOAD_DIR': run_dir / 'uploads', 'MODEL_DIR': run_dir / 'models'})
            trained = seed(app)
            database_errors = Counter()
            error_lock = threading.Lock()

            @event.listens_for(app.extensions['engine'], 'handle_error')
            def count_database_error(context):
                if has_request_context():
                    code = getattr(context.original_exception, 'args', ())
                    with error_lock:
                        database_errors[(request.endpoint, code[0] if code else 'unknown')] += 1

            stop = threading.Event()
            service = threading.Thread(target=serve_in_pycharm,
                                       kwargs={'app': app, 'open_browser': False, 'stop_event': stop})
            service.start()
            base = f'http://127.0.0.1:{front}'
            try:
                with requests.Session() as health:
                    health.trust_env = False
                    deadline = time.monotonic() + 15
                    while time.monotonic() < deadline:
                        try:
                            if health.get(base + '/api/v1/health', timeout=2).status_code == 200:
                                break
                        except requests.RequestException:
                            pass
                        time.sleep(.25)
                    else:
                        raise RuntimeError('本地压测服务没有通过健康检查。')
                print(f'开始压测，预热 {warmup} 秒并记录 {seconds} 秒，{USERS} 个并发用户。', flush=True)
                result = exercise(base, seconds, warmup)
                result.update(seed=SEED, items=ITEMS, behaviors=EVENTS, concurrent_users=USERS,
                              threads=8, logical_cpu_count=os.cpu_count(), platform=platform.platform(),
                              model=trained, candidate=(source == ROOT), data_kind='synthetic')
                with error_lock:
                    result['database_errors_including_warmup'] = [
                        {'endpoint': endpoint, 'driver_code': code, 'count': count}
                        for (endpoint, code), count in database_errors.items()
                    ]
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(json.dumps(result, indent=2), encoding='utf-8')
                print(json.dumps(result), flush=True)
            finally:
                stop.set()
                service.join(timeout=12)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT)
    parser.add_argument('--seconds', default=300, type=int)
    parser.add_argument('--warmup', default=10, type=int)
    parser.add_argument('--output', required=True, type=Path)
    options = parser.parse_args()
    if options.seconds < 5 or options.warmup < 0:
        parser.error('至少记录 5 秒，预热不能为负数。')
    run(options.source.resolve(), options.seconds, options.warmup, options.output.resolve())
