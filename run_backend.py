import os
import sys
import threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'backend'))
from waitress import serve
from campus_market.app import create_app


def maintenance(app, stop):
    from flask import g
    from campus_market.trade import expire_orders
    while not stop.wait(30):
        with app.app_context():
            g.db=app.extensions['session_factory']()
            try:
                expire_orders()
                g.db.commit()
            except Exception:
                g.db.rollback()
                app.logger.warning('到期订单检查未完成；将在下次检查重试。')
            finally:g.db.close()


if __name__=='__main__':
    app=create_app()
    stop=threading.Event()
    threading.Thread(target=maintenance,args=(app,stop),daemon=True).start()
    host=os.getenv('HOST','127.0.0.1');port=int(os.getenv('PORT',8000))
    print(f'后端服务：http://{host}:{port}；按Ctrl+C停止。',flush=True)
    try:serve(app,host=host,port=port,threads=8)
    finally:stop.set()
