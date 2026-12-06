"""Explicit synthetic fixtures, never a claim about real campus demand."""
from datetime import timedelta
from sqlalchemy import select
from werkzeug.security import generate_password_hash
from .models import Campus, Category, User, Item, ItemLog, Announcement, UserEvent, Setting, now

CATEGORIES = ['教材书籍', '数码设备', '生活用品', '运动户外', '兴趣乐器', '其他好物']


def dictionaries(db):
    if not db.scalar(select(Campus.id).limit(1)):
        db.add(Campus(id=1, name='本校'))
    if not db.scalar(select(Category.id).limit(1)):
        db.add_all(Category(id=i+1, name=name) for i, name in enumerate(CATEGORIES))
    db.flush()


def seed_demo(db):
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
    products=[
        ('Python程序设计入门教材',1,'25.00','轻微使用','内页完整，有少量课堂笔记，适合程序设计课程学习。'),
        ('简约无线键盘 奶油白',2,'68.00','几乎全新','无线键盘，按键正常，带接收器，适合宿舍学习。'),
        ('可调光护眼台灯',3,'35.00','轻微使用','暖白光台灯，亮度可调，配有电源线，底座有轻微划痕。'),
        ('轻量羽毛球拍 双拍套装',4,'45.00','轻微使用','双拍附拍套，拍线完整，适合课余运动，手胶有使用痕迹。'),
        ('数据结构与算法学习笔记',1,'18.00','轻微使用','数据结构教材与个人手写笔记，书页齐全，请面交查看版本。'),
        ('折叠头戴式耳机',2,'89.00','几乎全新','蓝牙和有线均可使用，附收纳袋，充电线齐全。'),
        ('宿舍桌面收纳组合',3,'20.00','几乎全新','收纳盒与笔筒组合，适合整理文具，已经清洁。'),
        ('运动水杯 600毫升',4,'15.00','全新','全新未使用的水杯，600毫升，请当面核对容量和材质。'),
        ('入门尤克里里 附琴包',5,'95.00','轻微使用','入门练习用，附琴包和拨片，琴面有轻微使用痕迹。'),
        ('桌面绿植装饰',6,'12.00','几乎全新','桌面小摆件，花盆和装饰绿植一套，适合学习桌布置。'),
        ('大学英语阅读教材',1,'16.00','轻微使用','教材保存完整，部分练习已填写，请面交确认适用版本。'),
        ('随身数码收纳包',2,'22.00','全新','全新收纳包，可放充电线、耳机和小配件。')]
    stamp=now()
    created=[]
    for index,(title,category,price,condition,description) in enumerate(products):
        seller=users[1] if index%3 else users[3]
        item=Item(seller_id=seller.id, category_id=category, campus_id=1,title=title,
            description=description+'\n此条为构造的演示商品，不是真实售卖信息。', price=price,
            condition=condition,meetup_location='校内图书馆门口',audit_status='approved',
            created_at=stamp-timedelta(days=12-index))
        db.add(item);db.flush();created.append(item)
        db.add(ItemLog(item_id=item.id,actor_id=users[0].id,audit_status='approved',trade_status='available',
            reason='演示数据初始化',created_at=item.created_at,
            snapshot={key:str(getattr(item,key)) if key=='price' else getattr(item,key)
                for key in ('title','description','category_id','campus_id','price','seller_id')}))
    for index,user in enumerate(users[2:]):
        for item in created:
            if item.seller_id==user.id:continue
            kind='favorite' if item.category_id in user.interests else 'view'
            db.add(UserEvent(user_id=user.id,item_id=item.id,event_type=kind,
                event_key=f'demo:{user.id}:{item.id}',created_at=stamp-timedelta(minutes=30+index)))
    db.add(Announcement(title='欢迎来到校园闲置',content='演示账号与商品均为构造样例。正式试用前请录入真实商品，并使用校内公共地点面交。',author_id=users[0].id))
    return True
