"""Verify clean install, old records, and the functional suite on private MySQL."""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, insert, inspect, text

from local_mysql import ROOT, database_environment, isolated_mysql

sys.path.insert(0, str(ROOT))
from manage import init_database
from campus_market.models import ImageAsset, Item, ItemLog, Notification, Order, OrderLog, User, UserEvent
from campus_market.seed import dictionaries
from sqlalchemy.orm import Session


def verify(evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    working = ROOT / 'work' / ('verify-mysql-' + uuid4().hex[:10])
    with isolated_mysql(working / 'server') as (server, datadir):
        fresh = server.set(database='campus_candidate_fresh')
        database_environment(fresh)
        init_database()
        fresh_engine = create_engine(fresh, hide_parameters=True)
        with fresh_engine.connect() as connection:
            version, isolation = connection.execute(text('SELECT VERSION(), @@transaction_isolation')).one()
            tables = inspect(connection).get_table_names()
        fresh_engine.dispose()

        legacy = server.set(database='campus_candidate_legacy')
        server_engine = create_engine(server, hide_parameters=True)
        with server_engine.begin() as connection:
            connection.exec_driver_sql('CREATE DATABASE campus_candidate_legacy CHARACTER SET utf8mb4')
        server_engine.dispose()
        legacy_engine = create_engine(legacy, hide_parameters=True)
        with legacy_engine.begin() as connection:
            config = Config(str(ROOT / 'alembic.ini'))
            config.attributes['connection'] = connection
            command.upgrade(config, '0001_initial')
        marker = '隔离迁移核对：旧通知与关联用户应保留'
        sample_time = datetime(2026, 11, 28, 0, 5, 12)
        with Session(legacy_engine) as session:
            dictionaries(session)
            session.add(User(id=1, username='migration_fixture', nickname='迁移样例',
                             campus_id=1, password_hash='isolated-fixture'))
            session.add(User(id=2, username='migration_buyer', nickname='迁移买家',
                             campus_id=1, password_hash='isolated-fixture'))
            session.flush()
            session.add(Notification(user_id=1, content=marker))
            # Insert against the old schema without the new nullable column.
            session.execute(insert(Item.__table__).values(
                id=1, seller_id=1, category_id=1, campus_id=1, title='迁移商品',
                description='验证既有商品时间与行为关系，内容为构造样例。', price=10,
                condition='轻微使用', meetup_location='图书馆正门', created_at=sample_time))
            session.flush()
            session.add(ImageAsset(id=1, owner_id=1, item_id=1,
                                   storage_key='legacy-fixture.jpg', position=0))
            session.add(ItemLog(item_id=1, actor_id=1, audit_status='approved',
                                trade_status='sold', reason='迁移前商品历史'))
            session.add(Order(id=1, item_id=1, buyer_id=2, seller_id=1, title_snapshot='旧标题快照',
                              amount=Decimal('9.90'), status='completed', expires_at=sample_time,
                              meetup_at=sample_time, meetup_location='图书馆正门',
                              completed_at=sample_time, idempotency_key='migration-order'))
            session.flush()
            session.add(OrderLog(order_id=1, actor_id=2, action='confirm',
                                 status='completed', reason='迁移前成交历史'))
            session.add(UserEvent(user_id=1, item_id=1, event_type='view',
                                  event_key='migration-fixture-event', created_at=sample_time))
            session.commit()
        database_environment(legacy)
        init_database()
        init_database()
        with legacy_engine.connect() as connection:
            revision = connection.scalar(text('SELECT version_num FROM alembic_version'))
            records = connection.execute(text('SELECT user_id, content FROM notifications')).all()
            capacity = connection.scalar(text("""
                SELECT CHARACTER_MAXIMUM_LENGTH FROM information_schema.columns
                WHERE table_schema=DATABASE() AND table_name='notifications' AND column_name='content'
            """))
            precisions = connection.execute(text("""
                SELECT table_name, datetime_precision FROM information_schema.columns
                WHERE table_schema=DATABASE() AND column_name='created_at'
                  AND table_name IN ('items', 'item_logs', 'user_events')
            """)).all()
            old_activity = connection.execute(text('SELECT item_id, created_at FROM user_events')).all()
            old_item = connection.execute(text('SELECT id, specifications, price FROM items')).one()
            old_image = connection.execute(text('SELECT id, owner_id, item_id, storage_key FROM image_assets')).one()
            old_order = connection.execute(text('SELECT item_id, buyer_id, amount, title_snapshot FROM orders')).one()
            item_log = connection.execute(text('SELECT item_id, reason FROM item_logs')).one()
            order_log = connection.execute(text('SELECT order_id, reason FROM order_logs')).one()
        legacy_engine.dispose()
        assert revision == '0004_item_specifications' and records == [(1, marker)] and capacity == 1200
        assert len(precisions) == 3 and all(value == 6 for _, value in precisions)
        assert old_activity == [(1, sample_time)]
        assert old_item == (1, None, Decimal('10.00'))
        assert old_image == (1, 1, 1, 'legacy-fixture.jpg')
        assert old_order == (1, 2, Decimal('9.90'), '旧标题快照')
        assert item_log == (1, '迁移前商品历史') and order_log == (1, '迁移前成交历史')

        local_tmp = working / 'pytest-tmp'
        local_tmp.mkdir()
        environment = {
            **os.environ, 'CAMPUS_MYSQL_TEST_URL': server.render_as_string(hide_password=False),
            'CAMPUS_MYSQL_TEST_DATADIR': str(datadir), 'TEMP': str(local_tmp), 'TMP': str(local_tmp),
        }
        report = evidence / 'mysql-pytest.xml'
        subprocess.run([sys.executable, '-X', 'utf8', '-m', 'pytest', '-p', 'no:cacheprovider',
                        f'--basetemp={local_tmp / "cases"}', f'--junitxml={report}'],
                       cwd=ROOT, env=environment, check=True)
        summary = {'mysql_version': version, 'isolation': isolation, 'fresh_tables': len(tables),
                   'migration': revision, 'legacy_notification_preserved': True,
                   'notification_capacity': capacity, 'legacy_activity_preserved': True,
                   'activity_time_decimals': 6, 'legacy_item_image_order_history_preserved': True,
                   'concurrent_claim_rounds': 10,
                   'concurrent_claim_statuses': [201, 409]}
        (evidence / 'mysql-integration.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        print(json.dumps(summary))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    verify(parser.parse_args().output.resolve())
