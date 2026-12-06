import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from dotenv import load_dotenv
ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/'.env')


def main():
    ports=[int(os.getenv('PORT',8000)),int(os.getenv('FRONTEND_PORT',5173))]
    for port in ports:
        with socket.socket() as sock:
            if sock.connect_ex(('127.0.0.1',port))==0:
                print(f'端口 {port} 已被使用，请先停止旧的预览服务或调整本地端口配置。')
                return 1
    check=subprocess.run([sys.executable,'-X','utf8','manage.py','check-db'],cwd=ROOT)
    if check.returncode:
        print('请先完成 .env 配置并运行 initialize.cmd。')
        return 1
    processes=[]
    try:
        flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
        for script in ['run_backend.py','run_frontend.py']:
            processes.append(subprocess.Popen([sys.executable,'-X','utf8',str(ROOT/script)],cwd=ROOT,creationflags=flags))
        print(f'打开 http://127.0.0.1:{ports[1]} 使用系统。按 Ctrl+C 停止前后端服务。',flush=True)
        while all(p.poll() is None for p in processes):time.sleep(1)
        print('服务已停止，请查看前面的错误提示。')
        return 1
    except KeyboardInterrupt:
        print('正在停止服务。')
        return 0
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:process.kill()


if __name__=='__main__':sys.exit(main())
