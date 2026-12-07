"""Transactional order state machine. Always lock item before order."""
from datetime import datetime, timezone, timedelta
from flask import Blueprint, g, request, current_app
from sqlalchemy import select, update
from .models import Item, User, Order, OrderLog, Review, UserEvent, RETAIL_REFERENCE_STATUS, now
from .common import (ApiError, body, text, integer, require_user, paginate,
                     iso, log_item, notify, record_event)

bp = Blueprint('trade', __name__)
ACTIVE = ('pending', 'meetup', 'disputed')
CONFIRMATION_WINDOW = timedelta(hours=2)


def order_dict(order, logs=False):
    data = {k: getattr(order, k) for k in ('id', 'item_id', 'buyer_id', 'seller_id',
        'title_snapshot', 'status', 'meetup_location', 'cancel_requested_by')}
    data['amount'] = str(order.amount)
    for key in ('created_at', 'expires_at', 'meetup_at', 'buyer_confirmed_at', 'seller_confirmed_at', 'completed_at'):
        data[key] = iso(getattr(order, key))
    data['confirmation_deadline'] = iso(order.meetup_at + CONFIRMATION_WINDOW)
    data['buyer_name'] = g.db.get(User, order.buyer_id).nickname
    data['seller_name'] = g.db.get(User, order.seller_id).nickname
    data['reviewed'] = bool(g.user and g.db.scalar(select(Review.id).where(
        Review.order_id == order.id, Review.reviewer_id == g.user.id)))
    if logs:
        data['logs'] = [dict(action=x.action, reason=x.reason, status=x.status, created_at=iso(x.created_at))
            for x in g.db.scalars(select(OrderLog).where(OrderLog.order_id == order.id).order_by(OrderLog.id))]
    return data


def add_log(order, action, reason='', actor=None):
    g.db.add(OrderLog(order_id=order.id, actor_id=actor, action=action, status=order.status, reason=reason))


def lock_order(identifier):
    item_id = g.db.scalar(select(Order.item_id).where(Order.id == identifier))
    if not item_id:
        raise ApiError('订单不存在', 404)
    item = g.db.scalar(select(Item).where(Item.id == item_id).with_for_update().execution_options(populate_existing=True))
    order = g.db.scalar(select(Order).where(Order.id == identifier).with_for_update().execution_options(populate_existing=True))
    return item, order


def release(item, order, status, reason, actor=None):
    order.status, order.cancel_requested_by = status, None
    if item.active_order_id == order.id:
        item.active_order_id = None
        seller = g.db.get(User, item.seller_id)
        item.trade_status = 'available' if item.audit_status == 'approved' and seller.status == 'active' else 'off_shelf'
        item.version += 1
        log_item(item, reason, actor)
    # Immutable reversal keeps historical experiments reproducible.
    record_event(order.buyer_id, order.item_id, 'order_cancelled', f'cancel:{order.id}')
    add_log(order, status, reason, actor)
    notify(order.buyer_id, f'订单「{order.title_snapshot}」已结束：{reason}', f'#/orders/{order.id}')
    notify(order.seller_id, f'订单「{order.title_snapshot}」已结束：{reason}', f'#/orders/{order.id}')


def expire_pending(limit=100):
    ids = g.db.scalars(select(Order.id).where(Order.status == 'pending', Order.expires_at <= now()).order_by(Order.item_id).limit(limit)).all()
    count = 0
    for identifier in ids:
        item, order = lock_order(identifier)
        if order.status == 'pending' and order.expires_at <= now():
            release(item, order, 'expired', '超过卖家接受期限')
            count += 1
    return count


def mark_overdue(order, stamp):
    if order.status != 'meetup' or order.meetup_at + CONFIRMATION_WINDOW > stamp:
        return False
    order.status = 'disputed'
    add_log(order, 'overdue_meetup', '超过交接确认截止时间，保留预留并等待核实')
    for uid in (order.buyer_id, order.seller_id):
        notify(uid, f'订单「{order.title_snapshot}」超过交接确认期限，请联系管理员核实交接情况', f'#/orders/{order.id}')
    return True


def expire_orders(limit=100):
    count = expire_pending(limit)
    stamp = now()
    ids = g.db.scalars(select(Order.id).where(Order.status == 'meetup', Order.meetup_at <= stamp - CONFIRMATION_WINDOW)
        .order_by(Order.item_id).limit(limit)).all()
    for identifier in ids:
        _, order = lock_order(identifier)
        count += int(mark_overdue(order, stamp))
    return count


def parse_meetup(value):
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if stamp.tzinfo is None:
            raise ValueError()
        result = stamp.astimezone(timezone.utc).replace(tzinfo=None)
    except (ValueError, TypeError, AttributeError):
        raise ApiError('预约时间必须包含时区')
    if not now() < result < now()+timedelta(days=30):
        raise ApiError('请选择未来30天内的面交时间')
    return result


@bp.post('/orders')
@require_user
def create_order():
    data = body()
    item_id = integer(data.get('item_id'))
    key = request.headers.get('Idempotency-Key', '')
    if not 8 <= len(key) <= 64:
        raise ApiError('缺少有效的幂等请求标识')
    item = g.db.scalar(select(Item).where(Item.id == item_id).with_for_update().execution_options(populate_existing=True))
    if not item:
        raise ApiError('商品不存在', 404)
    existing = g.db.scalar(select(Order).where(Order.buyer_id == g.user.id, Order.idempotency_key == key).with_for_update())
    if existing:
        if existing.item_id != item_id:
            raise ApiError('同一请求标识不能用于不同商品', 409)
        return {'data': order_dict(existing)}
    if item.trade_status == RETAIL_REFERENCE_STATUS:
        raise ApiError('零售参考商品仅供浏览和收藏', 409)
    if item.seller_id == g.user.id:
        raise ApiError('不能购买自己发布的商品', 409)
    if g.db.get(User, item.seller_id).status != 'active':
        raise ApiError('卖家当前不可交易', 409)
    if item.audit_status != 'approved' or item.trade_status != 'available':
        raise ApiError('商品已被预留、售出或暂不可交易', 409)
    stamp = parse_meetup(data.get('meetup_at'))
    location = text(data, 'meetup_location', 2, 120)
    # Conditional UPDATE also protects isolated SQLite tests where FOR UPDATE is ignored.
    claimed = g.db.execute(update(Item).where(Item.id == item.id, Item.trade_status == 'available',
        Item.audit_status == 'approved', Item.version == item.version).values(trade_status='reserved', version=Item.version+1))
    if claimed.rowcount != 1:
        raise ApiError('商品状态已变化，请刷新后重试', 409)
    order = Order(item_id=item.id, buyer_id=g.user.id, seller_id=item.seller_id,
        title_snapshot=item.title, amount=item.price, idempotency_key=key, meetup_at=stamp,
        meetup_location=location, expires_at=min(now()+timedelta(hours=current_app.config['ORDER_EXPIRY_HOURS']), stamp))
    g.db.add(order)
    g.db.flush()
    item.active_order_id = order.id
    log_item(item, '订单预留', g.user.id)
    add_log(order, 'created', '买家提交面交预约', g.user.id)
    record_event(g.user.id, item.id, 'order', f'order:{order.id}')
    notify(order.seller_id, f'收到「{item.title}」的购买预约', f'#/orders/{order.id}')
    return {'data': order_dict(order)}, 201


@bp.get('/orders')
@require_user
def orders():
    role = request.args.get('role', 'buyer')
    if role not in ('buyer', 'seller'):
        raise ApiError('请选择买入或卖出')
    stmt = select(Order).where((Order.buyer_id if role == 'buyer' else Order.seller_id) == g.user.id)
    if request.args.get('status'):
        stmt = stmt.where(Order.status == request.args['status'])
    rows, page = paginate(stmt.order_by(Order.created_at.desc()))
    return {'data': [order_dict(x) for x in rows], 'pagination': page}


@bp.get('/orders/<int:identifier>')
@require_user
def order_detail(identifier):
    order = g.db.get(Order, identifier)
    if not order or (g.user.id not in (order.buyer_id, order.seller_id) and g.user.role != 'admin'):
        raise ApiError('订单不存在或无权查看', 404)
    return {'data': order_dict(order, logs=True)}


@bp.post('/orders/<int:identifier>/<action>')
@require_user
def transition(identifier, action):
    item, order = lock_order(identifier)
    uid = g.user.id
    if uid not in (order.buyer_id, order.seller_id):
        raise ApiError('无权操作该订单', 403)
    data = body()
    reason = text(data, 'reason', 0, 500, '')
    stamp = now()
    if order.status == 'pending' and order.expires_at <= stamp:
        # Persist expiration with a successful response; UI sees the terminal state.
        release(item, order, 'expired', '超过卖家接受期限')
        return {'data': order_dict(order), 'message': '订单已超时，未执行本次操作'}
    if mark_overdue(order, stamp):
        return {'data': order_dict(order), 'message': '已超过交接确认期限，订单转入争议处理'}
    if action == 'accept':
        if uid != order.seller_id or order.status != 'pending':
            raise ApiError('仅卖家可以接受待处理订单', 409)
        if item.audit_status != 'approved':
            raise ApiError('商品当前不可交易', 409)
        order.status = 'meetup'
        add_log(order, action, '卖家接受约定时间和地点', uid)
    elif action == 'confirm':
        if order.status == 'completed':
            return {'data': order_dict(order)}
        if order.status != 'meetup' or order.cancel_requested_by:
            raise ApiError('当前订单不能确认交接', 409)
        field = 'buyer_confirmed_at' if uid == order.buyer_id else 'seller_confirmed_at'
        if getattr(order, field):
            return {'data': order_dict(order)}
        setattr(order, field, now())
        add_log(order, action, '买家确认交接' if uid == order.buyer_id else '卖家确认交接', uid)
        if order.buyer_confirmed_at and order.seller_confirmed_at:
            order.status, order.completed_at = 'completed', now()
            item.trade_status, item.active_order_id = 'sold', None
            item.version += 1
            log_item(item, '双方确认完成交易', uid)
            add_log(order, 'completed', '双方确认完成交易', uid)
            record_event(order.buyer_id, item.id, 'purchase', f'purchase:{order.id}')
    elif action == 'cancel':
        if order.status in ('cancelled', 'expired'):
            return {'data': order_dict(order)}
        if not reason:
            raise ApiError('请填写取消原因')
        if order.status == 'pending':
            release(item, order, 'cancelled', reason, uid)
        elif order.status == 'meetup' and not order.buyer_confirmed_at and not order.seller_confirmed_at:
            if order.cancel_requested_by and order.cancel_requested_by != uid:
                release(item, order, 'cancelled', reason, uid)
            else:
                order.cancel_requested_by = uid
                add_log(order, 'cancel_requested', reason, uid)
        else:
            raise ApiError('已经确认交接或存在争议，请通过争议处理', 409)
    elif action == 'dispute':
        if order.status not in ('meetup', 'disputed'):
            raise ApiError('当前订单不能进入争议处理', 409)
        if not reason:
            raise ApiError('请填写争议原因')
        order.status = 'disputed'
        add_log(order, action, reason, uid)
    else:
        raise ApiError('不支持的订单操作', 404)
    notify(order.seller_id if uid == order.buyer_id else order.buyer_id,
        f'订单「{order.title_snapshot}」有新进展', f'#/orders/{order.id}')
    return {'data': order_dict(order, logs=True)}


@bp.post('/orders/<int:identifier>/reviews')
@require_user
def review(identifier):
    _, order = lock_order(identifier)
    if order.status != 'completed' or g.user.id not in (order.buyer_id, order.seller_id):
        raise ApiError('仅已完成订单的交易双方可以评价', 403)
    if g.db.scalar(select(Review.id).where(Review.order_id == order.id, Review.reviewer_id == g.user.id)):
        raise ApiError('你已经评价过该订单', 409)
    data = body()
    target = order.seller_id if g.user.id == order.buyer_id else order.buyer_id
    result = Review(order_id=order.id, reviewer_id=g.user.id, reviewee_id=target,
        rating=integer(data.get('rating'), '星级', maximum=5), content=text(data, 'content', 2, 500))
    g.db.add(result)
    notify(target, '收到一条新的交易评价', '#/profile')
    return {'data': {'message': '评价已提交'}}, 201
