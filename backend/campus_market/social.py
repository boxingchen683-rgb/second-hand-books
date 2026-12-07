from flask import Blueprint, g
import secrets
from sqlalchemy import select, delete, or_
from .models import (Favorite, Item, User, Review, Conversation, Message, Report,
                     Order, Announcement, Notification, UserEvent, RETAIL_REFERENCE_STATUS, now)
from .common import (ApiError, require_user, body, integer, text, get_or_404,
                     paginate, iso, notify, record_event)
from .catalog import item_dict, accessible

bp = Blueprint('social', __name__)


@bp.put('/favorites/<int:item_id>')
@require_user
def favorite(item_id):
    item = get_or_404(Item, item_id)
    if not accessible(item) or item.seller_id == g.user.id:
        raise ApiError('该商品不能收藏', 409)
    if not g.db.scalar(select(Favorite.id).where(Favorite.user_id == g.user.id, Favorite.item_id == item_id)):
        g.db.add(Favorite(user_id=g.user.id, item_id=item_id))
        record_event(g.user.id, item_id, 'favorite', f'favorite:{g.user.id}:{item_id}:{secrets.token_hex(8)}')
    return {'data': {'is_favorite': True}}


@bp.delete('/favorites/<int:item_id>')
@require_user
def unfavorite(item_id):
    deleted = g.db.execute(delete(Favorite).where(Favorite.user_id == g.user.id, Favorite.item_id == item_id))
    if deleted.rowcount:
        record_event(g.user.id, item_id, 'unfavorite', f'unfavorite:{g.user.id}:{item_id}:{secrets.token_hex(8)}')
    return {'data': {'is_favorite': False}}


@bp.get('/favorites')
@require_user
def favorites():
    rows, page = paginate(select(Item).join(Favorite).where(Favorite.user_id == g.user.id).order_by(Favorite.created_at.desc()))
    result = []
    for item in rows:
        if accessible(item):
            result.append(item_dict(item))
        else:
            result.append({'id': item.id, 'unavailable': True, 'title': '该商品已失效', 'is_favorite': True})
    return {'data': result, 'pagination': page}


@bp.get('/users/<int:identifier>/reviews')
def reviews(identifier):
    get_or_404(User, identifier)
    rows, page = paginate(select(Review).where(Review.reviewee_id == identifier, Review.visible == True).order_by(Review.created_at.desc()))
    return {'data': [dict(rating=x.rating, content=x.content, created_at=iso(x.created_at),
        reviewer=g.db.get(User, x.reviewer_id).nickname) for x in rows], 'pagination': page}


@bp.post('/conversations')
@require_user
def create_conversation():
    item = get_or_404(Item, integer(body().get('item_id')))
    if item.trade_status == RETAIL_REFERENCE_STATUS or not accessible(item) or item.seller_id == g.user.id:
        raise ApiError('该商品不能发起留言', 409)
    conversation = g.db.scalar(select(Conversation).where(Conversation.item_id == item.id, Conversation.buyer_id == g.user.id))
    if not conversation:
        conversation = Conversation(item_id=item.id, buyer_id=g.user.id, seller_id=item.seller_id)
        g.db.add(conversation)
        g.db.flush()
    return {'data': {'id': conversation.id}}


@bp.get('/conversations')
@require_user
def conversations():
    stmt = select(Conversation).where(or_(Conversation.buyer_id == g.user.id, Conversation.seller_id == g.user.id))
    rows, page = paginate(stmt.order_by(Conversation.created_at.desc()))
    return {'data': [dict(id=x.id, item_id=x.item_id, title=g.db.get(Item, x.item_id).title,
        other_name=g.db.get(User, x.seller_id if x.buyer_id == g.user.id else x.buyer_id).nickname)
        for x in rows], 'pagination': page}


def participant(identifier):
    conversation = get_or_404(Conversation, identifier)
    if g.user.id not in (conversation.buyer_id, conversation.seller_id):
        raise ApiError('无权查看该留言会话', 403)
    return conversation


@bp.get('/conversations/<int:identifier>/messages')
@require_user
def messages(identifier):
    participant(identifier)
    rows, page = paginate(select(Message).where(Message.conversation_id == identifier).order_by(Message.id.desc()))
    for x in rows:
        if x.sender_id != g.user.id and not x.read_at:
            x.read_at = now()
    return {'data': [dict(id=x.id, sender_id=x.sender_id, content=x.content, created_at=iso(x.created_at))
        for x in reversed(rows)], 'pagination': page}


@bp.post('/conversations/<int:identifier>/messages')
@require_user
def send_message(identifier):
    conversation = participant(identifier)
    other = conversation.seller_id if g.user.id == conversation.buyer_id else conversation.buyer_id
    if g.db.get(User, other).status != 'active':
        raise ApiError('对方账号暂不可接收留言', 409)
    message = Message(conversation_id=identifier, sender_id=g.user.id, content=text(body(), 'content', 1, 2000))
    g.db.add(message)
    notify(other, '你收到了一条商品留言', f'#/messages/{identifier}')
    return {'data': {'message': '留言已发送'}}, 201


@bp.post('/reports')
@require_user
def report():
    data = body()
    target_type = data.get('target_type')
    models = {'item': Item, 'user': User, 'order': Order}
    if target_type not in models:
        raise ApiError('举报类型无效')
    target = get_or_404(models[target_type], integer(data.get('target_id')))
    if target_type == 'order' and g.user.id not in (target.buyer_id, target.seller_id):
        raise ApiError('不能举报他人的私有订单', 403)
    if target_type == 'item' and not accessible(target):
        raise ApiError('商品不存在', 404)
    result = Report(reporter_id=g.user.id, target_type=target_type, target_id=target.id,
        reason=text(data, 'reason', 5, 1000))
    g.db.add(result)
    return {'data': {'message': '举报已提交，处理结果将通过通知告知'}}, 201


@bp.get('/announcements')
def announcements():
    rows, page = paginate(select(Announcement).where(Announcement.published == True).order_by(Announcement.created_at.desc()))
    return {'data': [dict(id=x.id, title=x.title, content=x.content, created_at=iso(x.created_at)) for x in rows], 'pagination': page}


@bp.get('/notifications')
@require_user
def notifications():
    rows, page = paginate(select(Notification).where(Notification.user_id == g.user.id).order_by(Notification.created_at.desc()))
    return {'data': [dict(id=x.id, content=x.content, link=x.link, read=bool(x.read_at), created_at=iso(x.created_at)) for x in rows], 'pagination': page}


@bp.post('/notifications/<int:identifier>/read')
@require_user
def mark_read(identifier):
    message = get_or_404(Notification, identifier)
    if message.user_id != g.user.id:
        raise ApiError('无权操作', 403)
    message.read_at = now()
    return {'data': {'read': True}}
