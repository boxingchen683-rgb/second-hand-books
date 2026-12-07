from datetime import datetime, timedelta
from decimal import Decimal

from campus_market.models import Item, Order


def test_specs_search_filters_and_admin_history(app, account):
    seller, admin, buyer = (account(name) for name in ('seller', 'admin', 'buyer'))
    textbook = {
        'title': '同济第八版上下册', 'description': '高等数学教材，上下册书页保存完整。',
        'price': '28.00', 'condition': '轻微使用', 'category_id': 1, 'campus_id': 1,
        'meetup_location': '图书馆正门',
        'specifications': {'edition': '第八版', 'isbns': ['978-7-04-058981-8', '9787040588682']},
    }
    assert seller.post('/items', {**textbook, 'specifications': {'isbns': ['9787040589817']}}).status_code == 400
    assert seller.post('/items', {**textbook, 'category_id': 2}).status_code == 400
    saved = seller.post('/items', textbook)
    assert saved.status_code == 201
    book = saved.json['data']['id']
    correct_specs = {'edition': '第八版', 'isbns': ['9787040589818', '9787040588682']}
    assert saved.json['data']['specifications'] == correct_specs
    assert seller.post(f'/items/{book}/submit').status_code == 200
    assert admin.post(f'/admin/items/{book}/review', {'decision': 'rejected', 'reason': '请补充笔记范围'}).status_code == 200
    legacy_edit = {key: value for key, value in textbook.items() if key != 'specifications'}
    revision = seller.patch(f'/items/{book}', {**legacy_edit, 'description': '高数上下册完整，笔记集中在上册。'})
    assert revision.json['data']['specifications'] == correct_specs
    assert seller.post(f'/items/{book}/submit').status_code == 200
    assert admin.post(f'/admin/items/{book}/review', {'decision': 'approved', 'reason': '已补充说明'}).status_code == 200
    assert buyer.get(f'/admin/items/{book}/history').status_code == 403
    history = admin.get(f'/admin/items/{book}/history?page_size=2').json
    assert [log['audit_status'] for log in history['data']] == ['approved', 'pending']
    assert history['pagination']['has_more']

    with app.extensions['session_factory']() as db:
        for title, description, specs in [
            ('教材补充读物', '参考同济高数及书号9787040589818。', None),
            ('罗技 K380 无线键盘', '圆形键帽，适合在校使用。', {'model': 'K380'}),
            ('罗技 K380S 无线键盘', '兼容旧版 K380 的保护套。', {'model': 'K380S'}),
            ('索尼降噪耳机', '蓝牙折叠式耳机，保护盒一并转让。', {'model': 'WH-1000XM3'}),
        ]:
            db.add(Item(seller_id=2, category_id=1 if specs is None else 2, campus_id=1,
                        title=title, description=description, specifications=specs, price=32,
                        condition='轻微使用', meetup_location='图书馆正门', audit_status='approved'))
        db.commit()
    for query in ('高数同济', '高数 同济', 'ISBN: 978-7-04-058981-8', '978 7 04 058981 8'):
        result = buyer.get('/items', query_string={'q': query, 'page_size': 1}).json
        assert result['data'][0]['id'] == book
    for query, expected in [('K380键盘', 'K380'), ('K380S', 'K380S'), ('WH1000XM3', 'WH-1000XM3'),
                            ('WH 1000XM3', 'WH-1000XM3'), ('ＷＨ－１０００ＸＭ３', 'WH-1000XM3')]:
        result = buyer.get('/items', query_string={'q': query}).json
        assert [item['specifications']['model'] for item in result['data']] == [expected]
    result = buyer.get('/items', query_string={
        'q': '高数同济', 'kind': 'trade', 'condition': '轻微使用', 'min_price': '28', 'max_price': '28',
    }).json
    assert [item['id'] for item in result['data']] == [book]
    assert buyer.get('/items?min_price=80&max_price=30').status_code == 400


def test_statistics_public_counts_and_local_day_amounts(app, account, monkeypatch):
    from campus_market import statistics

    monkeypatch.setattr(statistics, 'now', lambda: datetime(2026, 12, 7, 5))
    admin = account('admin')
    assert admin.get('/admin/statistics?days=7').json['data']['available_items'] == 1
    with app.extensions['session_factory']() as db:
        for status, trade, seller in [('draft', 'available', 2), ('approved', 'reference', 2),
                                     ('approved', 'available', 4), ('approved', 'reserved', 2)]:
            db.add(Item(seller_id=seller, category_id=1, campus_id=1, title='统计验证用商品',
                        description='隔离样例，核对状态不会混入在售统计。', price=15, condition='轻微使用',
                        meetup_location='图书馆正门', audit_status=status, trade_status=trade))
        stamp = datetime(2026, 12, 6, 16)
        for index, (offset, amount, status) in enumerate([
            (-1, '12.34', 'completed'), (0, '45.60', 'completed'),
            (1, '100.00', 'cancelled'), (-8*86400, '10.00', 'completed'),
        ]):
            completed_at = stamp + timedelta(seconds=offset)
            db.add(Order(item_id=1, buyer_id=3, seller_id=2, title_snapshot='已登记商品',
                         amount=Decimal(amount), status=status, meetup_location='图书馆正门',
                         expires_at=completed_at, meetup_at=completed_at, completed_at=completed_at,
                         idempotency_key=f'period-{index}'))
        db.commit()
    assert admin.patch('/admin/users/4', {'status': 'disabled', 'reason': '核对停用口径'}).status_code == 200
    data = admin.get('/admin/statistics?days=7').json['data']
    assert (data['items'], data['available_items'], data['reference_items'], data['pending_items']) == (5, 1, 1, 0)
    assert sum(category['count'] for category in data['available_categories']) == 1
    assert (data['completed_orders'], Decimal(data['completed_amount'])) == (3, Decimal('67.94'))
    assert data['period'] == {'days': 7, 'start': '2026-12-01', 'end': '2026-12-07',
                              'timezone': 'Asia/Shanghai', 'count': 2, 'amount': '57.94'}
    assert data['trend'] == [{'date': '2026-12-06', 'count': 1, 'amount': '12.34'},
                             {'date': '2026-12-07', 'count': 1, 'amount': '45.60'}]
    assert admin.get('/admin/statistics?days=30').json['data']['period']['amount'] == '67.94'
