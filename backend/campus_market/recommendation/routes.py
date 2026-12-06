from flask import Blueprint, current_app, g, request
from sqlalchemy import select
from .service import load, event_records, item_record
from ..models import Order, RecommendationLog, now
from ..catalog import available_statement, item_dict
from ..common import integer, ApiError

bp = Blueprint('recommendations', __name__)


@bp.get('/recommendations')
def recommend():
    limit = integer(request.args.get('limit', '8'), '推荐数量', maximum=30)
    strategy = request.args.get('strategy', 'hybrid')
    if strategy not in ('hybrid', 'content', 'cf', 'popular'):
        raise ApiError('不支持的推荐策略')
    stmt = available_statement()
    from ..models import Item
    if g.user:
        stmt = stmt.where(Item.seller_id != g.user.id, Item.id.not_in(select(Order.item_id).where(
            Order.buyer_id == g.user.id, Order.status == 'completed')))
    # Bounded candidate set documented in experiment and performance notes.
    candidates = g.db.scalars(stmt.order_by(Item.created_at.desc()).limit(500)).all()
    model = load(current_app.config['MODEL_DIR'])
    if model:
        ranked = model.rank([item_record(x) for x in candidates], g.user.id if g.user else None,
            event_records(g.db, now()), g.user.interests if g.user else [], now(), strategy, limit)
        version = model.version
    else:
        ranked = [dict(item_id=x.id, score=0, reason='最近发布，值得看看') for x in candidates[:limit]]
        version = 'fallback-newest'
    # Locking read sees current MySQL state rather than the transaction's older snapshot.
    ids = [x['item_id'] for x in ranked]
    live = {x.id: x for x in g.db.scalars(available_statement().where(Item.id.in_(ids)).with_for_update()
        .execution_options(populate_existing=True))} if ids else {}
    result = []
    for row in ranked:
        if row['item_id'] in live:
            result.append({**item_dict(live[row['item_id']]), 'reason': row['reason']})
    log = RecommendationLog(user_id=g.user.id if g.user else None, strategy=strategy,
        model_version=version, results=ranked)
    g.db.add(log)
    g.db.flush()
    return {'data': result, 'meta': {'model_version': version, 'request_id': log.id,
        'fallback': model is None, 'candidate_count': len(candidates)}}
