from flask import Blueprint, current_app, g, request
from sqlalchemy import select
from .service import load, event_records, item_record
from ..models import Item, Order, RecommendationLog, UserEvent, now
from ..catalog import available_statement, item_cards
from ..common import body, integer, require_user, ApiError

bp = Blueprint('recommendations', __name__)


@bp.get('/recommendations')
def recommend():
    limit = integer(request.args.get('limit', '8'), '推荐数量', maximum=30)
    strategy = request.args.get('strategy', 'hybrid')
    if strategy not in ('hybrid', 'content', 'cf', 'popular'):
        raise ApiError('不支持的推荐策略')
    user_id = g.user.id if g.user else None
    stmt = available_statement()
    if user_id is not None:
        stmt = stmt.where(Item.seller_id != user_id, Item.id.not_in(select(Order.item_id).where(
            Order.buyer_id == user_id, Order.status == 'completed')))
    # Bounded candidate set documented in experiment and performance notes.
    candidates = g.db.scalars(stmt.order_by(Item.created_at.desc(), Item.id.desc()).limit(500)).all()
    model = load(current_app.config['MODEL_DIR'])
    if model:
        stamp = now()
        history = event_records(g.db, stamp, user_id=user_id) if user_id is not None else []
        ranked = model.rank([item_record(x) for x in candidates], user_id, history,
                            g.user.interests if g.user else [], stamp, strategy, limit, trained_popularity=True)
        version = model.version
    else:
        ranked = [dict(item_id=x.id, score=0, reason='最近发布，值得看看') for x in candidates[:limit]]
        version = 'fallback-newest'
    # Scoring is read-only and can outlast an order update. End that snapshot so
    # the response and its log use a fresh eligibility check without reserving rows.
    g.db.rollback()
    ids = [x['item_id'] for x in ranked]
    live = {x.id: x for x in g.db.scalars(stmt.where(Item.id.in_(ids)))} if ids else {}
    visible = [row for row in ranked if row['item_id'] in live]
    cards = item_cards([live[row['item_id']] for row in visible])
    result = [{**card, 'reason': row['reason']} for row, card in zip(visible, cards)]
    log = RecommendationLog(user_id=user_id, strategy=strategy,
        model_version=version, results=[{**row, 'position': index} for index, row in enumerate(visible, 1)])
    g.db.add(log)
    g.db.flush()
    return {'data': result, 'meta': {'model_version': version, 'request_id': log.id,
        'fallback': model is None, 'candidate_count': len(candidates),
        'exposure_enabled': bool(g.user and current_app.config.get('RECOMMENDATION_EXPOSURES'))}}


@bp.post('/recommendations/<int:request_id>/exposures')
@require_user
def record_exposures(request_id):
    if not current_app.config.get('RECOMMENDATION_EXPOSURES'):
        raise ApiError('当前未开启推荐曝光记录', 403, 'exposure_disabled')
    item_ids = body().get('item_ids')
    if not isinstance(item_ids, list) or not 1 <= len(item_ids) <= 30:
        raise ApiError('曝光记录需要 1 至 30 个商品编号')
    item_ids = set(integer(identifier) for identifier in item_ids)
    # Lock the response and read the latest events so concurrent retries stay idempotent.
    log = g.db.scalar(select(RecommendationLog).where(RecommendationLog.id == request_id,
                      RecommendationLog.user_id == g.user.id).with_for_update())
    if not log:
        raise ApiError('推荐请求不存在', 404, 'not_found')
    if not item_ids <= {row['item_id'] for row in log.results}:
        raise ApiError('曝光商品必须属于该次推荐结果')
    keys = {identifier: f'recommendation-exposure:{log.id}:{identifier}' for identifier in item_ids}
    used_keys = set(g.db.scalars(select(UserEvent.event_key)
                    .where(UserEvent.event_key.in_(list(keys.values()))).with_for_update()))
    added = [UserEvent(user_id=g.user.id, item_id=identifier, event_type='exposure', event_key=key)
             for identifier, key in keys.items() if key not in used_keys]
    g.db.add_all(added)
    return {'data': {'recorded': len(added)}}
