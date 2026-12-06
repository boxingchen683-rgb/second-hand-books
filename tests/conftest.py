from datetime import timedelta
import pytest
from werkzeug.security import generate_password_hash
from campus_market.app import create_app
from campus_market.models import Base, User, Category, Campus, Item


@pytest.fixture
def app(tmp_path):
    app = create_app({'TESTING': True, 'DATABASE_URL': f'sqlite:///{tmp_path}/test.db',
        'UPLOAD_DIR': tmp_path/'uploads', 'MODEL_DIR': tmp_path/'models'})
    Base.metadata.create_all(app.extensions['engine'])
    with app.extensions['session_factory']() as db:
        db.add_all([Campus(id=1, name='测试校区'), Category(id=1, name='教材书籍'), Category(id=2, name='数码设备')])
        db.flush()
        hashed = generate_password_hash('TestPassword123!')
        db.add_all([User(id=i, username=name, password_hash=hashed, nickname=nick, campus_id=1,
            role='admin' if i == 1 else 'student') for i, name, nick in
            [(1, 'admin', '管理员'), (2, 'seller', '卖家'), (3, 'buyer', '买家'), (4, 'other', '另一买家')]])
        db.flush()
        db.add(Item(id=1, seller_id=2, category_id=1, campus_id=1, title='Python程序设计教材',
            description='一本保存完好的Python程序设计教材，内页完整，有少量笔记。', price=25,
            condition='轻微使用', meetup_location='图书馆门口', audit_status='approved'))
        db.commit()
    yield app
    app.extensions['engine'].dispose()


@pytest.fixture
def account(app):
    def build(name):
        client = app.test_client()
        result = client.post('/api/v1/auth/login', json={'username': name, 'password': 'TestPassword123!'})
        assert result.status_code == 200, result.json
        csrf = result.json['data']['csrf_token']
        class Account:
            def get(self, path, **kw):
                return client.get('/api/v1'+path, **kw)
            def request(self, method, path, data=None, headers=None, **kw):
                return client.open('/api/v1'+path, method=method,
                    headers={'X-CSRF-Token': csrf, **(headers or {})}, json=data if data is not None else {}, **kw)
            def post(self, path, data=None, **kw):
                return self.request('POST', path, data, **kw)
            def patch(self, path, data=None, **kw):
                return self.request('PATCH', path, data, **kw)
        obj = Account()
        obj.client, obj.csrf = client, csrf
        return obj
    return build


@pytest.fixture
def order_data():
    from campus_market.models import now
    return {'item_id': 1, 'meetup_location': '图书馆门口',
        'meetup_at': (now()+timedelta(days=2)).isoformat()+'Z'}
