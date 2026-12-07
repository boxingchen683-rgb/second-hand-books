"""Run a reproducible campus marketplace demo in its own loopback database."""

import argparse
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from local_mysql import ROOT, database_environment, free_port, isolated_mysql

sys.path.insert(0, str(ROOT))
from main import serve_in_pycharm
from manage import init_database
from campus_market.app import create_app
from campus_market.recommendation.service import train
from campus_market.seed import seed_demo
from retail_demo import seed_retail_references


def demo(open_browser):
    work = ROOT / 'work'
    work.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix='answer-demo-', dir=work) as directory:
        run_path = Path(directory).resolve()
        run_path.relative_to(work.resolve())
        with isolated_mysql(run_path / 'server') as (server, _):
            database_environment(server.set(database='campus_candidate_demo'))
            backend_port = free_port()
            frontend_port = free_port()
            while frontend_port == backend_port:
                frontend_port = free_port()
            os.environ.update(PORT=str(backend_port), FRONTEND_PORT=str(frontend_port),
                              RECOMMENDATION_EXPOSURES='false')
            init_database()
            app = create_app({'UPLOAD_DIR': run_path / 'uploads', 'MODEL_DIR': run_path / 'models'})
            with app.extensions['session_factory']() as db:
                seed_demo(db, app.config['UPLOAD_DIR'])
                references = seed_retail_references(db, app.config['UPLOAD_DIR'])
                db.commit()
                train(db, app.config['MODEL_DIR'])
            app.config['RETAIL_REFERENCES'] = references
            print(f'本次会话使用独立 MySQL，含真实商品资料的交易演示样例及 {len(references)} 件零售参考商品。', flush=True)
            print('演示账号 demo_seller、demo_buyer、demo_admin，演示密码 DemoCampus2026!', flush=True)
            return serve_in_pycharm(app, open_browser=open_browser)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-open', action='store_true')
    raise SystemExit(demo(open_browser=not parser.parse_args().no_open))
