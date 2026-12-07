"""Campus trade fixtures based on documented products and simulated activity."""
from datetime import timedelta
from decimal import Decimal
from shutil import copyfile
from sqlalchemy import select
from werkzeug.security import generate_password_hash
from .demo_products import DATA_DIR, demo_photo_records, demo_products
from .models import Campus, Category, User, Item, ItemLog, ImageAsset, Announcement, UserEvent, Setting, now

CATEGORIES = ['教材书籍', '数码设备', '生活用品', '运动户外', '兴趣乐器', '其他好物']


def dictionaries(db):
    if not db.scalar(select(Campus.id).limit(1)):
        db.add(Campus(id=1, name='本校'))
    if not db.scalar(select(Category.id).limit(1)):
        db.add_all(Category(id=i+1, name=name) for i, name in enumerate(CATEGORIES))
    db.flush()


def seed_demo(db, upload_dir):
    dictionaries(db)
    if db.scalar(select(User.id).where(User.username == 'demo_seller')):
        return False
    if not db.get(Setting, 'data_mode'):
        db.add(Setting(key='data_mode', value='demo'))
    password = generate_password_hash('DemoCampus2026!')
    users=[]
    for name,nickname,role,interests in [('demo_admin','校园管理员','admin',[]),
        ('demo_seller','林同学','student',[1,4]),('demo_buyer','陈同学','student',[1,2]),
        ('demo_mia','小夏','student',[3,5]),('demo_chen','阿哲','student',[2,4])]:
        row=User(username=name, nickname=nickname, role=role, password_hash=password, campus_id=1, interests=interests)
        db.add(row);users.append(row)
    db.flush()
    products = demo_products()
    upload_dir.mkdir(parents=True, exist_ok=True)
    stamp=now()
    created=[]
    for index, product in enumerate(products):
        seller=users[1] if index%3 else users[3]
        item=Item(seller_id=seller.id, category_id=product['category_id'], campus_id=1, title=product['title'],
            description=product['description'], price=Decimal(product['demo_price']),
            specifications=product.get('specifications'),
            condition=product['condition'],meetup_location='校内图书馆门口',audit_status='approved',
            created_at=stamp-timedelta(days=len(products)-index))
        db.add(item);db.flush();created.append(item)
        for position, (filename, storage_key, _) in enumerate(demo_photo_records(product)):
            copyfile(DATA_DIR / filename, upload_dir / storage_key)
            db.add(ImageAsset(owner_id=seller.id, item_id=item.id, storage_key=storage_key, position=position))
        db.add(ItemLog(item_id=item.id,actor_id=users[0].id,audit_status='approved',trade_status='available',
            reason='演示数据初始化',created_at=item.created_at,
            snapshot={key:str(getattr(item,key)) if key=='price' else getattr(item,key)
                for key in ('title','description','category_id','campus_id','price','seller_id','specifications')}))
    for index,user in enumerate(users[2:]):
        for item in created:
            if item.seller_id==user.id:continue
            kind='favorite' if item.category_id in user.interests else 'view'
            db.add(UserEvent(user_id=user.id,item_id=item.id,event_type=kind,
                event_key=f'demo:{user.id}:{item.id}',created_at=stamp-timedelta(minutes=30+index)))
    db.add(Announcement(title='欢迎来到校园闲置',
        content='详情页可查看公开商品和图片出处。可使用演示账号体验预约、面交确认和评价。',
        author_id=users[0].id))
    return True
