from sqlalchemy import select
from campus_market.models import Item, Order, User, Favorite


def test_registration_cannot_create_admin(app):
    client = app.test_client()
    result = client.post('/api/v1/auth/register', json={'username': 'fresh', 'password': 'Password123!',
        'nickname': '新同学', 'campus_id': 1, 'role': 'admin'})
    assert result.status_code == 200
    assert result.json['data']['user']['role'] == 'student'
    assert client.get('/api/v1/admin/users').status_code == 403


def test_csrf_and_object_authorization(account, order_data):
    buyer, other = account('buyer'), account('other')
    assert buyer.client.post('/api/v1/orders', json=order_data).status_code == 403
    order = buyer.post('/orders', order_data, headers={'Idempotency-Key': 'test-key-0001'}).json['data']
    assert other.get(f'/orders/{order["id"]}').status_code == 404
    assert other.post(f'/orders/{order["id"]}/confirm').status_code == 403


def test_full_trade_idempotency_price_snapshot_and_reviews(account, order_data):
    buyer, seller = account('buyer'), account('seller')
    data = {**order_data, 'amount': '0.01', 'price': '0.01'}
    first = buyer.post('/orders', data, headers={'Idempotency-Key': 'test-key-0002'})
    assert first.status_code == 201, first.json
    oid = first.json['data']['id']
    assert first.json['data']['amount'] == '25.00'
    repeat = buyer.post('/orders', data, headers={'Idempotency-Key': 'test-key-0002'})
    assert repeat.status_code == 200 and repeat.json['data']['id'] == oid
    assert account('other').post('/orders', order_data, headers={'Idempotency-Key': 'other-key-0002'}).status_code == 409
    assert buyer.post(f'/orders/{oid}/accept').status_code == 409
    assert buyer.post(f'/orders/{oid}/reviews', {'rating': 5, 'content': '提前评价'}).status_code == 403
    assert seller.post(f'/orders/{oid}/accept').status_code == 200
    assert buyer.post(f'/orders/{oid}/confirm').json['data']['status'] == 'meetup'
    assert buyer.post(f'/orders/{oid}/cancel', {'reason': '已经交接不能取消'}).status_code == 409
    assert seller.post(f'/orders/{oid}/confirm').json['data']['status'] == 'completed'
    assert seller.post(f'/orders/{oid}/confirm').json['data']['status'] == 'completed'
    assert buyer.post(f'/orders/{oid}/reviews', {'rating': 5, 'content': '交易顺利，教材完整'}).status_code == 201
    assert buyer.post(f'/orders/{oid}/reviews', {'rating': 5, 'content': '重复评价'}).status_code == 409
    assert account('other').get('/items').json['data'] == []
    assert buyer.get('/recommendations').json['data'] == []


def test_two_party_cancel_releases_item(account, order_data):
    buyer, seller = account('buyer'), account('seller')
    oid = buyer.post('/orders', order_data, headers={'Idempotency-Key': 'cancel-key-0001'}).json['data']['id']
    seller.post(f'/orders/{oid}/accept')
    assert buyer.post(f'/orders/{oid}/cancel', {'reason': '预约时间不合适'}).json['data']['status'] == 'meetup'
    assert buyer.post(f'/orders/{oid}/confirm').status_code == 409
    assert seller.post(f'/orders/{oid}/cancel', {'reason': '同意取消预约'}).json['data']['status'] == 'cancelled'
    assert len(buyer.get('/items').json['data']) == 1


def test_blocked_item_dispute_cannot_relist(account, order_data):
    buyer, admin = account('buyer'), account('admin')
    oid = buyer.post('/orders', order_data, headers={'Idempotency-Key': 'block-key-0001'}).json['data']['id']
    response = admin.post('/admin/items/1/review', {'decision': 'blocked', 'reason': '商品信息需核实'})
    assert response.status_code == 200
    assert buyer.get(f'/orders/{oid}').json['data']['status'] == 'disputed'
    assert admin.post(f'/admin/orders/{oid}/resolve', {'decision': 'completed', 'reason': '不能代替双方确认'}).status_code == 400
    assert admin.post(f'/admin/orders/{oid}/resolve', {'decision': 'cancelled', 'reason': '双方证实没有交接物品', 'handover_resolved': True}).status_code == 200
    assert buyer.get('/items').json['data'] == []


def test_publish_edit_reaudit_and_favorites(account):
    seller, admin, buyer = account('seller'), account('admin'), account('buyer')
    payload = {'title': '数据结构教材', 'description': '数据结构教材，书页齐全，有少量课堂笔记。', 'price': '18.50',
        'category_id': 1, 'campus_id': 1, 'condition': '轻微使用', 'meetup_location': '图书馆门口', 'image_ids': []}
    result = seller.post('/items', payload)
    assert result.status_code == 201, result.json
    iid = result.json['data']['id']
    assert buyer.get(f'/items/{iid}').status_code == 404
    assert seller.post(f'/items/{iid}/submit').status_code == 200
    assert admin.post(f'/admin/items/{iid}/review', {'decision': 'approved', 'reason': '描述信息完整'}).status_code == 200
    assert buyer.request('PUT', f'/favorites/{iid}').status_code == 200
    assert buyer.request('PUT', f'/favorites/{iid}').status_code == 200
    assert len(buyer.get('/favorites').json['data']) == 1
    assert seller.patch(f'/items/{iid}', {**payload, 'price': '20.00'}).json['data']['audit_status'] == 'draft'
    assert buyer.get('/favorites').json['data'][0]['unavailable']


def test_private_messages_reports_announcements(account):
    buyer, seller, other, admin = [account(x) for x in ('buyer', 'seller', 'other', 'admin')]
    cid = buyer.post('/conversations', {'item_id': 1}).json['data']['id']
    assert other.get(f'/conversations/{cid}/messages').status_code == 403
    assert buyer.post(f'/conversations/{cid}/messages', {'content': '<script>alert(1)</script> 可以面交吗？'}).status_code == 201
    assert len(seller.get(f'/conversations/{cid}/messages').json['data']) == 1
    assert buyer.post('/reports', {'target_type': 'item', 'target_id': 1, 'reason': '商品图片与描述似乎不一致'}).status_code == 201
    rid = admin.get('/admin/reports').json['data'][0]['id']
    assert admin.patch(f'/admin/reports/{rid}', {'status': 'resolved', 'result': '已与卖家核实并补充说明'}).status_code == 200
    assert buyer.get('/notifications').json['data']
    aid = admin.post('/admin/announcements', {'title': '面交提醒', 'content': '请在校内公共地点面交并检查物品。'}).json['data']['id']
    assert buyer.get('/announcements').json['data']
    admin.patch(f'/admin/announcements/{aid}', {'published': False})
    assert buyer.get('/announcements').json['data'] == []


def test_disabled_session_revoked(account):
    buyer, admin = account('buyer'), account('admin')
    assert admin.patch('/admin/users/3', {'status': 'disabled', 'reason': '测试账号停用'}).status_code == 200
    assert buyer.get('/orders').status_code == 401


def test_forged_purchase_signal_rejected(account):
    assert account('buyer').post('/events', {'item_id': 1, 'event_type': 'purchase'}).status_code == 400
