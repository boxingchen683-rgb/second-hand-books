from decimal import Decimal, InvalidOperation
from functools import wraps
from flask import g, request
from sqlalchemy import select
from .models import ItemLog, Notification, UserEvent


class ApiError(Exception):
    def __init__(self, message, status=400, code='invalid_request'):
        self.message, self.status, self.code = message, status, code


def require_user(fn=None, *, admin=False):
    def decorate(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if not g.user:
                raise ApiError('请先登录', 401, 'unauthenticated')
            if g.user.status != 'active':
                raise ApiError('账号已停用，请联系管理员处理已有订单', 403, 'account_disabled')
            if admin and g.user.role != 'admin':
                raise ApiError('需要管理员权限', 403, 'forbidden')
            return f(*args, **kwargs)
        return wrapped
    return decorate(fn) if fn else decorate


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError('请提交有效的JSON对象')
    return data


def text(data, key, minimum=1, maximum=500, default=None):
    value = data.get(key, default)
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise ApiError(f'{key} 需要 {minimum} 至 {maximum} 个字符')
    return value.strip()


def integer(value, name='编号', minimum=1, maximum=2**31-1):
    try:
        if isinstance(value, bool) or str(int(value)) != str(value):
            raise ValueError()
        value = int(value)
    except (ValueError, TypeError, OverflowError):
        raise ApiError(f'{name} 必须为整数')
    if not minimum <= value <= maximum:
        raise ApiError(f'{name} 超出允许范围')
    return value


def money(value):
    try:
        result = Decimal(str(value))
        if not result.is_finite() or result <= 0 or result > 99999999 or result != result.quantize(Decimal('.01')):
            raise ValueError()
        return result
    except (ValueError, TypeError, InvalidOperation):
        raise ApiError('价格必须大于0，最多两位小数')


def get_or_404(model, identifier):
    obj = g.db.get(model, identifier)
    if obj is None:
        raise ApiError('记录不存在', 404, 'not_found')
    return obj


def pagination_params(maximum=50):
    page = integer(request.args.get('page', '1'), '页码', maximum=10000)
    size = integer(request.args.get('page_size', '12'), '每页数量', maximum=maximum)
    return page, size


def paginate(stmt, maximum=50):
    page, size = pagination_params(maximum)
    rows = g.db.scalars(stmt.limit(size+1).offset((page-1)*size)).all()
    return rows[:size], dict(page=page, page_size=size, has_more=len(rows)>size)


def iso(value):
    return value.isoformat(timespec='seconds') + 'Z' if value else None


def log_item(item, reason, actor_id=None):
    g.db.add(ItemLog(item_id=item.id, actor_id=actor_id, audit_status=item.audit_status,
                     trade_status=item.trade_status, reason=reason, snapshot={
                         'title': item.title, 'description': item.description, 'category_id': item.category_id,
                         'campus_id': item.campus_id, 'price': str(item.price), 'seller_id': item.seller_id,
                         'specifications': item.specifications or {}}))


def notify(user_id, content, link=''):
    g.db.add(Notification(user_id=user_id, content=content, link=link))


def record_event(user_id, item_id, kind, key):
    if not g.db.scalar(select(UserEvent.id).where(UserEvent.event_key == key)):
        g.db.add(UserEvent(user_id=user_id, item_id=item_id, event_type=kind, event_key=key))
