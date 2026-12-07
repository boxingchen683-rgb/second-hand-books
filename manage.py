"""Local management commands. Credentials stay in local configuration."""
import argparse
import getpass
import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent/'backend'))
from sqlalchemy import URL, create_engine, text, select, inspect
from alembic.config import Config
from alembic import command
from alembic.script import ScriptDirectory
from campus_market.config import ROOT, configuration
from campus_market.app import create_app
from campus_market.seed import dictionaries, seed_demo
from campus_market.admin_bootstrap import create_administrator


def server_url(url):
    # URL.set(database=None) keeps the old database on SQLAlchemy 2.x.
    # Build an explicit server-only URL before the new schema exists.
    return URL.create(url.drivername, username=url.username, password=url.password,
        host=url.host, port=url.port, query=dict(url.query))


def init_database():
    config=configuration()
    url=config['DATABASE_URL']
    name=url.database
    if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{0,63}',name) or name.lower() in {'mysql','sys','performance_schema','information_schema'}:
        raise RuntimeError('请使用独立的毕业设计数据库名称。')
    if not url.username:
        raise RuntimeError('请先在 .env 中填写已有的 MySQL 账号与密码。')
    server=create_engine(server_url(url),hide_parameters=True)
    with server.connect() as conn:
        exists=conn.scalar(text('SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME=:name'),{'name':name})
        if not exists:
            conn.execute(text(f'CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci'))
            conn.commit()
    cfg=Config(str(ROOT/'alembic.ini'))
    known_revisions={revision.revision for revision in ScriptDirectory.from_config(cfg).walk_revisions()}
    engine=create_engine(url,hide_parameters=True)
    with engine.connect() as conn:
        tables=inspect(conn).get_table_names()
        if tables and 'alembic_version' not in tables:
            raise RuntimeError('目标数据库已经有其他表；请改用全新的空数据库名称。')
        if 'alembic_version' in tables:
            versions=conn.execute(text('SELECT version_num FROM alembic_version')).scalars().all()
            if versions and (len(versions) != 1 or versions[0] not in known_revisions):
                raise RuntimeError('目标库的迁移版本不属于当前项目，请人工核对。')
    command.upgrade(cfg,'head')
    app=create_app()
    with app.extensions['session_factory']() as db:
        dictionaries(db)
        db.commit()
    print('数据库及基础字典已初始化。没有删除任何已有数据。')


def main():
    parser=argparse.ArgumentParser(description='校园闲置平台管理工具')
    parser.add_argument('action',choices=['check-db','init-db','create-admin','seed-demo','train','expire-orders'])
    args=parser.parse_args()
    if args.action=='init-db':
        init_database();return
    app=create_app()
    if args.action=='check-db':
        with app.extensions['engine'].connect() as conn:
            conn.execute(text('SELECT 1'))
        print('MySQL连接成功。');return
    from flask import g
    with app.app_context():
        g.db=app.extensions['session_factory']()
        try:
            if args.action=='create-admin':
                username=input('管理员账号（小写英文/数字/下划线）：').strip()
                password=getpass.getpass('管理员密码（输入不可见）：')
                if password!=getpass.getpass('再次输入密码：'):raise ValueError('两次密码不一致')
                create_administrator(g.db, username, password)
                print('管理员账号已建立。')
            elif args.action=='seed-demo':
                added = seed_demo(g.db, app.config['UPLOAD_DIR'])
                print('已导入附真实资料与图片的交易演示商品。' if added else '已有演示数据，本次未重复写入。')
                print('本地演示账号：demo_admin / demo_seller / demo_buyer；演示密码：DemoCampus2026!')
            elif args.action=='train':
                from campus_market.recommendation.service import train
                print(json.dumps(train(g.db,app.config['MODEL_DIR']),ensure_ascii=False))
            elif args.action=='expire-orders':
                from campus_market.trade import expire_orders
                print('已处理超时订单：',expire_orders())
            g.db.commit()
        except:
            g.db.rollback();raise
        finally:
            g.db.close()


if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError) as error:
        print(str(error));sys.exit(1)
    except Exception as error:
        # Driver exceptions can contain connection details. Do not print them.
        print(f'操作失败（{type(error).__name__}）。请核对MySQL服务、账号权限和本地配置；未输出连接信息。')
        sys.exit(1)
