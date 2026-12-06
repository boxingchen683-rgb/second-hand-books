from datetime import timedelta
from campus_market.models import now, Item, UserEvent, ItemLog
from campus_market.recommendation.engine import HybridRecommender, aggregate
from campus_market.recommendation.service import train


def corpus():
    stamp=now()
    products=[dict(id=i+1,seller_id=9,category_id=1 if i<3 else 2,
        title=title,description=title+'闲置物品，保存完整',created_at=stamp-timedelta(days=5))
        for i,title in enumerate(['Python编程教材','Python程序设计书籍','Python算法学习资料','羽毛球运动双拍','户外运动羽毛球拍','羽毛球训练套装'])]
    events=[]
    for user,ids in [(1,[1,2]),(2,[1,2,3]),(3,[4,5,6])]:
        for iid in ids:
            events.append(dict(user_id=user,item_id=iid,event_type='favorite',event_key=f'{user}:{iid}',created_at=stamp-timedelta(days=1)))
    return products,events,stamp


def test_personalization_and_new_user_interests():
    items,events,stamp=corpus();model=HybridRecommender().fit(items,events,stamp)
    ranked=model.rank([items[2],items[3]],1,events,[],stamp,'hybrid',2)
    assert ranked[0]['item_id']==3
    cold=model.rank(items,None,events,[2],stamp,'hybrid',3)
    assert all(x['item_id']>=4 for x in cold)


def test_item_cf_and_missing_neighbor_fallback():
    items,events,stamp=corpus();model=HybridRecommender().fit(items,events,stamp)
    ranked=model.rank([items[2],items[3]],1,events,[],stamp,'cf',2)
    assert ranked[0]['item_id']==3 and ranked[0]['components']['cf']>0
    assert len(model.rank(items,999,[],[],stamp,'hybrid',3))==3


def test_immutable_revocations_and_future_events():
    _,_,stamp=corpus()
    events=[dict(user_id=1,item_id=1,event_type=kind,event_key=key,created_at=stamp+timedelta(minutes=minutes))
        for kind,key,minutes in [('favorite','f1',-8),('unfavorite','u1',-7),('order','order:9',-6),
            ('order_cancelled','cancel:9',-5),('purchase','p1',1)]]
    assert aggregate(events,stamp)=={}
    assert aggregate(events,stamp-timedelta(minutes=7,seconds=30))[(1,1)]>0


def test_training_and_live_availability_filter(app,account):
    with app.extensions['session_factory']() as db:
        db.add(Item(id=2,seller_id=2,category_id=1,campus_id=1,title='Python算法教材',
            description='Python算法教材，内页完整，有少量课堂笔记。',price=18,condition='轻微使用',
            meetup_location='图书馆门口',audit_status='approved'))
        db.add(UserEvent(user_id=3,item_id=1,event_type='favorite',event_key='test-favorite',created_at=now()-timedelta(minutes=2)))
        db.commit();report=train(db,app.config['MODEL_DIR'])
        assert report['items']==2
        db.get(Item,2).trade_status='sold';db.commit()
    result=account('buyer').get('/recommendations')
    assert result.status_code==200 and result.json['meta']['fallback'] is False
    assert 2 not in [x['id'] for x in result.json['data']]


def test_chinese_query_and_untrusted_sort(account):
    buyer=account('buyer')
    assert len(buyer.get('/items?q=程序设计').json['data'])==1
    assert buyer.get('/items?sort=price;DROP%20TABLE%20users').status_code==400


def test_corrupt_model_uses_available_items_fallback(app,account):
    folder=app.config['MODEL_DIR'];folder.mkdir()
    (folder/'model.joblib').write_bytes(b'not-a-valid-model')
    result=account('buyer').get('/recommendations')
    assert result.status_code==200 and result.json['meta']['fallback'] is True
    assert [row['id'] for row in result.json['data']]==[1]


def test_training_preserves_previous_usable_model(app,account):
    with app.extensions['session_factory']() as db:
        train(db,app.config['MODEL_DIR'])
        train(db,app.config['MODEL_DIR'])
    (app.config['MODEL_DIR']/'model.joblib').write_bytes(b'corrupt')
    result=account('buyer').get('/recommendations')
    assert result.status_code==200 and result.json['meta']['fallback'] is False
    assert len(result.json['data'])==1
