from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from threading import Barrier
from sqlalchemy import select,func,create_engine,inspect
from alembic.config import Config
from alembic import command
from flask import g
from PIL import Image
from campus_market.models import Item,Order,ItemLog,now
from campus_market.trade import expire_pending,expire_orders


def test_expiration_releases_and_preserves_status(app,account,order_data):
    buyer=account('buyer')
    oid=buyer.post('/orders',order_data,headers={'Idempotency-Key':'expires-key-0001'}).json['data']['id']
    with app.extensions['session_factory']() as db:
        db.get(Order,oid).expires_at=now()-timedelta(seconds=1);db.commit()
    with app.app_context():
        g.db=app.extensions['session_factory']()
        assert expire_pending()==1;g.db.commit();g.db.close()
    assert buyer.get('/orders/'+str(oid)).json['data']['status']=='expired'
    assert len(buyer.get('/items').json['data'])==1


def test_concurrent_claim_exactly_one_order(app,account,order_data):
    buyer,other=account('buyer'),account('other');barrier=Barrier(2)
    def buy(user,key):
        barrier.wait()
        return user.post('/orders',order_data,headers={'Idempotency-Key':key}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(buy,buyer,'parallel-buy-0001');b=pool.submit(buy,other,'parallel-buy-0002')
        statuses=[a.result(),b.result()]
    assert statuses.count(201)==1 and all(x in (201,409,503) for x in statuses)
    with app.extensions['session_factory']() as db:
        assert db.scalar(select(func.count()).select_from(Order))==1
        item=db.get(Item,1)
        assert item.trade_status=='reserved' and item.active_order_id is not None


def test_image_content_validation_and_owner_access(account):
    seller,other=account('seller'),account('other')
    bad=seller.client.post('/api/v1/images',headers={'X-CSRF-Token':seller.csrf},
        data={'file':(BytesIO(b'<script>bad</script>'),'picture.jpg')})
    assert bad.status_code==400
    stream=BytesIO();Image.new('RGB',(10,10),'green').save(stream,'PNG');stream.seek(0)
    good=seller.client.post('/api/v1/images',headers={'X-CSRF-Token':seller.csrf},
        data={'file':(stream,'photo.png')})
    assert good.status_code==201
    url=good.json['data']['url']
    assert seller.client.get(url).status_code==200
    assert other.client.get(url).status_code==404


def test_migration_recreates_schema(tmp_path):
    root=Path(__file__).resolve().parents[1]
    engine=create_engine('sqlite:///'+str(tmp_path/'migration.db'))
    with engine.begin() as conn:
        cfg=Config(str(root/'alembic.ini'));cfg.attributes['connection']=conn
        command.upgrade(cfg,'head')
        assert {'users','items','orders','recommendation_logs','alembic_version'}<=set(inspect(conn).get_table_names())
    engine.dispose()


def test_overdue_meetup_keeps_reservation_until_resolved(app,account,order_data):
    buyer,seller,admin=account('buyer'),account('seller'),account('admin')
    oid=buyer.post('/orders',order_data,headers={'Idempotency-Key':'overdue-meetup-01'}).json['data']['id']
    assert seller.post(f'/orders/{oid}/accept').status_code==200
    seller.post(f'/orders/{oid}/confirm')
    with app.extensions['session_factory']() as db:
        db.get(Order,oid).meetup_at=now()-timedelta(hours=2, seconds=1);db.commit()
    with app.app_context():
        g.db=app.extensions['session_factory']()
        assert expire_orders()==1;g.db.commit();g.db.close()
    assert buyer.get(f'/orders/{oid}').json['data']['status']=='disputed'
    assert buyer.get('/items').json['data']==[]
    assert buyer.post(f'/orders/{oid}/confirm').status_code==409
    assert admin.post(f'/admin/orders/{oid}/resolve',{'decision':'resume','reason':'双方已重新约定交接'}).status_code==400
    resolved=admin.post(f'/admin/orders/{oid}/resolve',{'decision':'resume','reason':'双方已重新约定交接',
        'meetup_at':order_data['meetup_at']})
    assert resolved.status_code==200 and resolved.json['data']['seller_confirmed_at']
    assert buyer.post(f'/orders/{oid}/confirm').json['data']['status']=='completed'
