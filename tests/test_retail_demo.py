from io import BytesIO

from PIL import Image

from campus_market.models import Category
from campus_market.seed import seed_demo
from scripts.retail_demo import seed_retail_references


def test_retail_reference_photos_and_transaction_boundary(app, account, order_data):
    with app.extensions['session_factory']() as db:
        db.add_all([Category(id=3, name='生活用品'), Category(id=4, name='运动户外')])
        db.flush()
        references = seed_retail_references(db, app.config['UPLOAD_DIR'])
        db.commit()
    app.config['RETAIL_REFERENCES'] = references
    client = app.test_client()

    catalog = client.get('/api/v1/items?page_size=50').json['data']
    shown = {item['id'] for item in catalog if item['trade_status'] == 'reference'}
    assert shown == references.keys()
    for identifier in shown:
        item = client.get(f'/api/v1/items/{identifier}').json['data']
        assert item['retail_reference'] == references[identifier]
        image = client.get(item['images'][0]['url'])
        assert image.status_code == 200 and image.mimetype == 'image/jpeg'
        with Image.open(BytesIO(image.data)) as photo:
            assert photo.width >= 700 and photo.height >= 700
            photo.verify()

    mouse = client.get('/api/v1/items?q=M185').json['data']
    assert len(mouse) == 1 and '京东' in mouse[0]['retail_reference']['source_name']
    identifier = mouse[0]['id']
    buyer = account('buyer')
    assert buyer.request('PUT', f'/favorites/{identifier}').status_code == 200
    assert buyer.post('/conversations', {'item_id': identifier}).status_code == 409
    assert buyer.post('/orders', {**order_data, 'item_id': identifier},
                      headers={'Idempotency-Key': 'retail-reference-test'}).status_code == 409
    recommended = buyer.get('/recommendations').json['data']
    assert [item['id'] for item in recommended] == [1]
    assert buyer.post('/orders', order_data,
                      headers={'Idempotency-Key': 'campus-item-test'}).status_code == 201


def test_campus_demo_uses_bundled_photos_and_published_details(app):
    upload_dir = app.config['UPLOAD_DIR']
    with app.extensions['session_factory']() as db:
        db.add_all(Category(id=i, name=name) for i, name in
                   enumerate(('生活用品', '运动户外', '兴趣乐器', '其他好物'), start=3))
        db.flush()
        assert seed_demo(db, upload_dir)
        db.commit()
        assert not seed_demo(db, upload_dir)
    client = app.test_client()
    items = client.get('/api/v1/items?page_size=50').json['data']
    demo_items = [item for item in items if item.get('demo_source')]
    assert len(demo_items) == 13
    seen_images = set()
    for item in demo_items:
        assert item['trade_status'] == 'available'
        assert item['demo_source']['url'].startswith('https://')
        for preview in item['images']:
            assert preview['credit']['url'].startswith('https://')
            response = client.get(preview['url'])
            assert response.status_code == 200 and response.mimetype == 'image/jpeg'
            with Image.open(BytesIO(response.data)) as image:
                image.verify()
            seen_images.add(preview['url'])
    assert len(seen_images) == 14
    search = client.get('/api/v1/items', query_string={'q': '高数 同济'}).json['data']
    assert len(search) == 1
    detail = client.get(f"/api/v1/items/{search[0]['id']}").json['data']
    assert '9787040589818' in detail['description'] and '9787040588682' in detail['description']
    assert len(detail['images']) == 2
