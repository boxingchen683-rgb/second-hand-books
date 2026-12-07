"""Run this file in PyCharm using the current project's .venv interpreter."""
import os
import sys
import threading
import time
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def serve_in_pycharm(app, *, open_browser=True, stop_event=None):
    from waitress import create_server
    from run_backend import maintenance
    from run_frontend import Handler

    backend_port = int(os.getenv('PORT', '8000'))
    frontend_port = int(os.getenv('FRONTEND_PORT', '5173'))
    if backend_port == frontend_port:
        print('前端和后端端口不能相同，请检查本地 .env。')
        return 1

    backend = None
    frontend = None
    stop = stop_event or threading.Event()
    frontend_worker = None
    try:
        backend = create_server(app, host=os.getenv('HOST', '127.0.0.1'),
            port=backend_port, threads=8)
        frontend = ThreadingHTTPServer(('127.0.0.1', frontend_port), Handler)
        workers = [
            threading.Thread(target=backend.run, name='campus-backend', daemon=True),
            threading.Thread(target=frontend.serve_forever, name='campus-frontend', daemon=True),
            threading.Thread(target=maintenance, args=(app, stop),
                name='campus-order-maintenance', daemon=True),
        ]
        for worker in workers:
            worker.start()
        frontend_worker = workers[1]

        address = f'http://127.0.0.1:{frontend_port}'
        for _ in range(50):
            if not all(worker.is_alive() for worker in workers[:2]):
                print('网站服务未能正常运行，请检查端口占用。')
                return 1
            try:
                with urlopen(f'{address}/api/v1/health', timeout=1) as response:
                    if response.status == 200:
                        break
            except (URLError, OSError, TimeoutError):
                time.sleep(.2)
        else:
            print('网站启动超时，请检查本机端口和服务状态。')
            return 1

        print(f'网站已启动：{address} ；在 PyCharm 点击停止按钮即可关闭。', flush=True)
        if open_browser:
            try:
                webbrowser.open(address, new=2)
            except OSError:
                print('浏览器未自动打开，请手动访问上面的地址。')
        while not stop.wait(.5):
            if not all(worker.is_alive() for worker in workers[:2]):
                print('网站服务意外停止，请重新运行 main.py。')
                return 1
        return 0
    except KeyboardInterrupt:
        print('网站已停止。')
        return 0
    except OSError:
        print('端口可能已被旧服务占用，请停止旧的运行实例后重试。')
        return 1
    finally:
        stop.set()
        if frontend:
            if frontend_worker and frontend_worker.is_alive():
                frontend.shutdown()
            frontend.server_close()
        if backend:
            backend.close()
        app.extensions['engine'].dispose()


def main():
    os.chdir(ROOT)
    if Path(sys.prefix).resolve() != (ROOT / '.venv').resolve():
        print(f'请在 PyCharm 把项目解释器设置为 {ROOT / ".venv" / "Scripts" / "python.exe"}。')
        return 1
    try:
        from dotenv import load_dotenv
        from manage import init_database
        from campus_market.app import create_app
        from first_run import ensure_initial_administrator
    except ImportError:
        print('项目依赖尚未就绪，请在本地运行 setup.cmd 后再启动。')
        return 1
    load_dotenv(ROOT / '.env', override=False)
    try:
        init_database()
        app = create_app()
        if not ensure_initial_administrator(app):
            print('尚未创建网站管理员。本次未启动；下次运行 main.py 可继续设置。')
            app.extensions['engine'].dispose()
            return 1
    except (RuntimeError, ValueError) as error:
        print(f'启动准备未完成：{error}')
        return 1
    except Exception as error:
        # Driver exceptions can contain the connection URL. Never print them.
        print(f'启动准备失败（{type(error).__name__}）。请检查本地数据库服务与配置。')
        return 1
    return serve_in_pycharm(app)


if __name__ == '__main__':
    sys.exit(main())
