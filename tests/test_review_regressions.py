from datetime import timedelta
from io import BytesIO

from flask import g
from PIL import Image
from sqlalchemy import select

from campus_market.models import Item, ItemLog, Notification, OrderLog, now
from campus_market.recommendation.engine import HybridRecommender
from campus_market.trade import expire_orders, parse_meetup


def accepted_order(account, order_data):
    buyer, seller = account('buyer'), account('seller')
    response = buyer.post('/orders', order_data, headers={'Idempotency-Key': 'review-regression'})
    assert response.status_code == 201
    order_id = response.json['data']['id']
    assert seller.post(f'/orders/{order_id}/accept').status_code == 200
    return buyer, seller, order_id


def test_confirm_after_meeting_time(app, account, order_data, monkeypatch):
    buyer, seller, order_id = accepted_order(account, order_data)
    stamp = parse_meetup(order_data['meetup_at']) + timedelta(seconds=1)
    monkeypatch.setattr('campus_market.trade.now', lambda: stamp)
    with app.app_context(), app.extensions['session_factory']() as db:
        g.db = db
        assert expire_orders() == 0
        db.commit()
    first = buyer.post(f'/orders/{order_id}/confirm').json['data']
    assert first['status'] == 'meetup' and first['buyer_confirmed_at']
    assert seller.post(f'/orders/{order_id}/confirm').json['data']['status'] == 'completed'


def test_completed_cancellation_clears_pending_request(account, order_data):
    buyer, seller, order_id = accepted_order(account, order_data)
    assert buyer.post(f'/orders/{order_id}/cancel', {'reason': '提出取消'}).status_code == 200
    result = seller.post(f'/orders/{order_id}/cancel', {'reason': '同意取消'}).json['data']
    assert result['status'] == 'cancelled' and result['cancel_requested_by'] is None
    assert any(log['action'] == 'cancel_requested' for log in result['logs'])


def test_maximum_cancellation_reason_fits_both_logs(app, account, order_data):
    buyer, seller, order_id = accepted_order(account, order_data)
    buyer.post(f'/orders/{order_id}/cancel', {'reason': '提出取消'})
    reason = '理' * 500
    result = seller.post(f'/orders/{order_id}/cancel', {'reason': reason})
    assert result.status_code == 200
    with app.extensions['session_factory']() as db:
        for model in (OrderLog, ItemLog):
            last_reason = db.scalar(select(model.reason).order_by(model.id.desc()).limit(1))
            assert len(last_reason) <= model.__table__.c.reason.type.length
            assert reason in last_reason


def test_long_administration_notifications_fit_storage(app, account):
    admin, buyer = account('admin'), account('buyer')
    assert buyer.post('/reports', {'target_type': 'item', 'target_id': 1, 'reason': '需要管理员核实'}).status_code == 201
    report_id = admin.get('/admin/reports').json['data'][0]['id']
    with app.extensions['session_factory']() as db:
        item = db.get(Item, 1)
        item.title, item.audit_status = '书' * 100, 'pending'
        db.commit()
    audit_reason, report_result = '审' * 500, '核' * 1000
    assert admin.post('/admin/items/1/review', {'decision': 'approved', 'reason': audit_reason}).status_code == 200
    assert admin.patch(f'/admin/reports/{report_id}', {'status': 'resolved', 'result': report_result}).status_code == 200
    with app.extensions['session_factory']() as db:
        notifications = db.scalars(select(Notification.content)).all()
    limit = Notification.__table__.c.content.type.length
    assert all(len(content) <= limit for content in notifications)
    assert any(report_result in content for content in notifications)
    assert any(audit_reason in content for content in notifications)


def test_retry_submit_owned_pending_item(account):
    admin, seller, other = account('admin'), account('seller'), account('other')
    assert seller.patch('/items/1', {
        'title': '重新审核的教材', 'description': '书页完整，保留少量划线与读书笔记。',
        'price': '25.00', 'category_id': 1, 'campus_id': 1, 'condition': '轻微使用',
        'meetup_location': '图书馆门口',
    }).status_code == 200
    assert seller.post('/items/1/submit').status_code == 200
    assert seller.post('/items/1/submit').status_code == 200
    assert other.post('/items/1/submit').status_code == 404
    assert [row['id'] for row in admin.get('/admin/items?audit_status=pending').json['data']] == [1]


def test_delisted_item_hides_detail_media_and_favorites(app, account):
    seller, buyer, admin = account('seller'), account('buyer'), account('admin')
    stream = BytesIO()
    Image.new('RGB', (10, 10)).save(stream, 'PNG')
    stream.seek(0)
    uploaded = seller.client.post('/api/v1/images', headers={'X-CSRF-Token': seller.csrf},
                                  data={'file': (stream, 'photo.png')}).json['data']
    from campus_market.models import ImageAsset
    with app.extensions['session_factory']() as db:
        db.get(ImageAsset, uploaded['id']).item_id = 1
        db.commit()
    assert buyer.request('PUT', '/favorites/1').status_code == 200
    guest = app.test_client()
    assert guest.get(uploaded['url']).status_code == 200
    assert seller.post('/items/1/off-shelf').status_code == 200
    assert seller.get('/items/1').status_code == admin.get('/items/1').status_code == 200
    assert guest.get('/api/v1/items/1').status_code == 404
    assert guest.get(uploaded['url']).status_code == 404
    assert buyer.get('/favorites').json['data'][0]['unavailable'] is True


def test_itemcf_keeps_similarity_strength_and_explains_fallback():
    stamp = now()
    items = [dict(id=i, seller_id=9, category_id=i, title=f'物品 {i}',
                  description=f'闲置 {i}', created_at=stamp-timedelta(days=2)) for i in range(1, 5)]
    events = [dict(user_id=user, item_id=item, event_type='favorite', event_key=f'{user}:{item}',
                   created_at=stamp-timedelta(days=1))
              for user, item in [(1, 1), (2, 1), (2, 2), (3, 1), (3, 2), (4, 1), (4, 3), (5, 3)]]
    model = HybridRecommender().fit(items, events, stamp)
    ranked = model.rank(items[1:], 1, events, [], stamp, 'cf')
    assert [row['item_id'] for row in ranked] == [2, 3, 4]
    assert ranked[0]['score'] > ranked[1]['score'] > ranked[2]['score']
    assert ranked[2]['reason'] == '最近发布，值得看看'
