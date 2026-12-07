from decimal import Decimal

from campus_market.models import Item


def add_item(db, title, description, price, *, status='approved', trade='available'):
    item = Item(seller_id=2, category_id=1, campus_id=1, title=title,
                description=description, price=Decimal(price), condition='轻微使用',
                meetup_location='图书馆正门', audit_status=status, trade_status=trade)
    db.add(item)
    db.flush()
    return item.id


def test_search_campus_alias_and_multiple_terms(app):
    with app.extensions['session_factory']() as db:
        target = add_item(db, '同济版高等数学教材', '完整上下册，附同济习题解析。', '22.00')
        in_description = add_item(db, '教材习题册', '适合同济版高等数学课程使用。', '10.00')
        add_item(db, '同济高数', '尚未完成管理员审核的草稿。', '15.00', status='pending')
        add_item(db, '同济高数', '只用于验证已售商品被过滤。', '15.00', trade='sold')
        db.commit()
    client = app.test_client()
    query = {'q': '高数　同济', 'category_id': '1', 'campus_id': '1', 'page_size': '1'}
    first = client.get('/api/v1/items', query_string=query).get_json()
    assert [item['id'] for item in first['data']] == [target]
    assert first['pagination'] == {'page': 1, 'page_size': 1, 'has_more': True}
    second = client.get('/api/v1/items', query_string={**query, 'page': '2'}).get_json()
    assert [item['id'] for item in second['data']] == [in_description]
    assert second['pagination']['has_more'] is False
    by_price = client.get('/api/v1/items', query_string={**query, 'sort': 'price_asc'}).get_json()
    assert [item['id'] for item in by_price['data']] == [in_description]
    by_max_price = client.get('/api/v1/items', query_string={**query, 'max_price': '15'}).get_json()
    assert [item['id'] for item in by_max_price['data']] == [in_description]


def test_search_normalizes_full_width_and_keeps_punctuation_literal(app):
    with app.extensions['session_factory']() as db:
        target = add_item(db, '机械键盘 ＵＳＢ－Ｃ', '键帽齐全，ＵＳＢ－Ｃ 连接。', '35.00')
        db.commit()
    client = app.test_client()
    matched = client.get('/api/v1/items', query_string={'q': 'USB-C', 'sort': 'relevance'}).get_json()
    assert [item['id'] for item in matched['data']] == [target]
    wildcard = client.get('/api/v1/items', query_string={'q': '%_'}).get_json()
    assert wildcard['data'] == []
