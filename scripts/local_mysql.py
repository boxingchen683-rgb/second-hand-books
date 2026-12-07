"""Own one disposable, loopback-only MySQL instance for demos and acceptance."""

import os
import secrets
import shutil
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import pymysql
from sqlalchemy import URL


ROOT = Path(__file__).resolve().parents[1]
MYSQL_FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def free_port():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        return listener.getsockname()[1]


@contextmanager
def isolated_mysql(folder):
    folder = folder.resolve()
    folder.relative_to(ROOT)
    folder.mkdir(parents=True, exist_ok=False)
    mysql = shutil.which('mysqld')
    if mysql is None:
        install = Path(r'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe')
        if not install.is_file():
            raise RuntimeError('请安装 MySQL 8.0，或将 mysqld 加入 PATH。')
        mysql = str(install)
    data, temp = folder / 'data', folder / 'tmp'
    temp.mkdir()
    common = [mysql, '--no-defaults', '--console', f'--basedir={Path(mysql).parent.parent}',
              f'--datadir={data}', f'--tmpdir={temp}']
    port = free_port()
    password = secrets.token_hex(24)
    username = 'campus_runner'
    sql_file = folder / 'create-test-user.sql'
    sql_file.write_text(
        f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{password}';\n"
        f"CREATE USER '{username}'@'127.0.0.1' IDENTIFIED BY '{password}';\n"
        f"GRANT ALL PRIVILEGES ON `campus_candidate_%`.* TO '{username}'@'127.0.0.1';\n"
        f"GRANT SHUTDOWN ON *.* TO '{username}'@'127.0.0.1';\n", encoding='ascii')
    url = URL.create('mysql+pymysql', username=username, password=password, host='127.0.0.1',
                     port=port, query={'charset': 'utf8mb4'})
    process = None
    ready = False

    def connect():
        return pymysql.connect(host=url.host, port=port, user=username, password=password,
                               connect_timeout=2, read_timeout=3, autocommit=True)

    try:
        with (folder / 'mysql.log').open('wb') as log:
            subprocess.run([*common, '--initialize-insecure'], stdout=log, stderr=log,
                           check=True, creationflags=MYSQL_FLAGS)
            process = subprocess.Popen([*common, '--bind-address=127.0.0.1', f'--port={port}',
                                        '--mysqlx=OFF', '--skip-name-resolve', f'--init-file={sql_file}',
                                        f'--pid-file={folder / "mysqld.pid"}'],
                                       stdout=log, stderr=log, creationflags=MYSQL_FLAGS)
            deadline = time.monotonic() + 25
            while process.poll() is None and time.monotonic() < deadline:
                try:
                    with connect() as connection:
                        with connection.cursor() as cursor:
                            cursor.execute('SELECT @@datadir, @@port')
                            directory, actual_port = cursor.fetchone()
                except pymysql.OperationalError:
                    time.sleep(.25)
                    continue
                if Path(directory).resolve() != data or actual_port != port:
                    raise RuntimeError('MySQL 实例与本次创建的数据目录不符。')
                ready = True
                break
            if not ready:
                raise RuntimeError(f'独立 MySQL 启动失败，请检查 {folder / "mysql.log"}。')
            sql_file.unlink(missing_ok=True)
            yield url, data
    finally:
        sql_file.unlink(missing_ok=True)
        if process is not None and process.poll() is None:
            try:
                if ready:
                    with connect() as connection:
                        with connection.cursor() as cursor:
                            cursor.execute('SHUTDOWN')
                else:
                    process.terminate()
                process.wait(timeout=12)
            except (pymysql.MySQLError, subprocess.TimeoutExpired):
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=8)


def database_environment(url):
    # Set every database field so a user's project .env cannot redirect an isolated run.
    os.environ.update(DB_HOST=url.host, DB_PORT=str(url.port), DB_NAME=url.database, DB_USER=url.username,
                      DB_PASSWORD=url.password, SECRET_KEY=secrets.token_hex(32), HOST='127.0.0.1',
                      COOKIE_SECURE='false')
