from flask import Blueprint, g, request
from sqlalchemy import select, func, delete, or_
from .models import (User, Item, Order, Report, Announcement, AdminLog, AuthSession,
                     Category, ItemLog, RETAIL_REFERENCE_STATUS, now)
from .common import (require_user, body, text, ApiError, get_or_404, paginate,
                     integer, iso, log_item, notify)
from .auth import public_user
from .catalog import item_dict, available_statement
from .statistics import completed_order_period
from .trade import order_dict, lock_order, release, add_log

bp = Blueprint('admin', __name__)


def audit(action, identifier, reason):
    g.db.add(AdminLog(admin_id=g.user.id, action=action, target_id=identifier, reason=reason))


@bp.get('/admin/users')
@require_user(admin=True)
def users():
    stmt = select(User)
    if request.args.get('number'):
        stmt = stmt.where(User.id == integer(request.args['number'], '账号编号'))
    search = request.args.get('q', '').strip()[:100]
    status = request.args.get('status')
    if search:
        stmt = stmt.where(or_(User.username.contains(search.lower(), autoescape=True),
                              User.nickname.contains(search, autoescape=True)))
    if status:
        stmt = stmt.where(User.status == status)
    rows, page = paginate(stmt.order_by(User.id.desc()))
    return {'data': [public_user(x) for x in rows], 'pagination': page}


@bp.patch('/admin/users/<int:identifier>')
@require_user(admin=True)
def user_status(identifier):
    user = get_or_404(User, identifier)
    if user.role == 'admin':
        raise ApiError('此界面不允许禁用管理员', 409)
    data = body()
    status, reason = data.get('status'), text(data, 'reason', 3, 500)
    if status not in ('active', 'disabled'):
        raise ApiError('无效账号状态')
    if status == 'disabled':
        # Lock active items in stable order before order rows, consistent with trade.
        affected = g.db.scalars(select(Order.id).where(
            (Order.buyer_id == user.id) | (Order.seller_id == user.id),
            Order.status.in_(('pending', 'meetup'))).order_by(Order.item_id)).all()
        for oid in affected:
            _, order = lock_order(oid)
            if order.status in ('pending', 'meetup'):
                order.status = 'disputed'
                add_log(order, 'account_disabled', reason, g.user.id)
        g.db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    user.status = status
    audit('user_status', user.id, reason)
    return {'data': public_user(user)}


@bp.get('/admin/items')
@require_user(admin=True)
def admin_items():
    stmt = select(Item)
    if request.args.get('number'):
        stmt = stmt.where(Item.id == integer(request.args['number'], '商品编号'))
    if request.args.get('audit_status'):
        stmt = stmt.where(Item.audit_status == request.args['audit_status'])
    search = request.args.get('q', '').strip()[:100]
    if search:
        stmt = stmt.where(Item.title.contains(search, autoescape=True))
    rows, page = paginate(stmt.order_by(Item.created_at.desc(), Item.id.desc()))
    return {'data': [item_dict(x, detail=True) for x in rows], 'pagination': page}


@bp.get('/admin/items/<int:identifier>/history')
@require_user(admin=True)
def item_history(identifier):
    get_or_404(Item, identifier)
    rows, page = paginate(select(ItemLog).where(ItemLog.item_id == identifier)
                          .order_by(ItemLog.created_at.desc(), ItemLog.id.desc()))
    return {'data': [{'audit_status': row.audit_status, 'trade_status': row.trade_status,
                      'reason': row.reason, 'created_at': iso(row.created_at)}
                     for row in rows], 'pagination': page}


@bp.post('/admin/items/<int:identifier>/review')
@require_user(admin=True)
def review_item(identifier):
    item = g.db.scalar(select(Item).where(Item.id == identifier).with_for_update())
    if not item:
        raise ApiError('商品不存在', 404)
    data = body()
    decision, reason = data.get('decision'), text(data, 'reason', 2, 500)
    if decision not in ('approved', 'rejected', 'blocked'):
        raise ApiError('审核决定无效')
    if decision in ('approved', 'rejected') and item.audit_status != 'pending':
        raise ApiError('只能通过或驳回待审核商品', 409)
    item.audit_status, item.audit_reason = decision, reason
    if decision == 'blocked' and item.active_order_id:
        order = g.db.scalar(select(Order).where(Order.id == item.active_order_id).with_for_update())
        if order and order.status in ('pending', 'meetup'):
            order.status = 'disputed'
            add_log(order, 'item_blocked', reason, g.user.id)
            notify(order.buyer_id, '订单商品已被屏蔽，请等待管理员处理', f'#/orders/{order.id}')
    log_item(item, reason, g.user.id)
    audit('item_review', item.id, reason)
    notify(item.seller_id, f'商品「{item.title}」审核结果：{reason}', '#/selling')
    return {'data': item_dict(item, detail=True)}


@bp.get('/admin/orders')
@require_user(admin=True)
def orders():
    stmt = select(Order)
    if request.args.get('status'):
        stmt = stmt.where(Order.status == request.args['status'])
    if request.args.get('number'):
        stmt = stmt.where(Order.id == integer(request.args['number'], '订单编号'))
    rows, page = paginate(stmt.order_by(Order.created_at.desc(), Order.id.desc()))
    return {'data': [order_dict(x) for x in rows], 'pagination': page}


@bp.post('/admin/orders/<int:identifier>/resolve')
@require_user(admin=True)
def resolve_order(identifier):
    item, order = lock_order(identifier)
    data = body()
    reason = text(data, 'reason', 5, 500)
    if order.status != 'disputed':
        raise ApiError('仅争议订单可以处理', 409)
    if data.get('decision') == 'cancelled':
        if data.get('handover_resolved') is not True:
            raise ApiError('必须先核实物品已归还或未发生交接')
        release(item, order, 'cancelled', reason, g.user.id)
    elif data.get('decision') == 'resume':
        if item.audit_status != 'approved' or any(g.db.get(User, uid).status != 'active' for uid in (order.buyer_id, order.seller_id)):
            raise ApiError('商品或账号仍受限，不能恢复交易', 409)
        if order.meetup_at <= now() or data.get('meetup_at'):
            from .trade import parse_meetup
            order.meetup_at = parse_meetup(data.get('meetup_at'))
        order.status, order.cancel_requested_by = 'meetup', None
        add_log(order, 'resolved', reason, g.user.id)
        for uid in (order.buyer_id, order.seller_id):
            notify(uid, f'订单「{order.title_snapshot}」已恢复双方确认，请查看约定时间', f'#/orders/{order.id}')
    else:
        raise ApiError('请选择取消订单或恢复双方确认，管理员不能代确认成交')
    audit('order_resolve', identifier, reason)
    return {'data': order_dict(order, logs=True)}


@bp.get('/admin/reports')
@require_user(admin=True)
def reports():
    stmt = select(Report)
    status = request.args.get('status')
    if status == 'unresolved':
        stmt = stmt.where(Report.status.in_(('open', 'processing')))
    elif status:
        stmt = stmt.where(Report.status == status)
    rows, page = paginate(stmt.order_by(Report.created_at.desc(), Report.id.desc()))
    targets = {}
    for kind, model, label in (('item', Item, Item.title), ('order', Order, Order.title_snapshot),
                               ('user', User, User.nickname)):
        ids = {row.target_id for row in rows if row.target_type == kind}
        if ids:
            targets[kind] = dict(g.db.execute(select(model.id, label).where(model.id.in_(ids))).all())
    return {'data': [dict(id=x.id, target_type=x.target_type, target_id=x.target_id, reason=x.reason,
        target_summary=targets.get(x.target_type, {}).get(x.target_id),
        status=x.status, result=x.result, created_at=iso(x.created_at)) for x in rows], 'pagination': page}


@bp.patch('/admin/reports/<int:identifier>')
@require_user(admin=True)
def handle_report(identifier):
    report = get_or_404(Report, identifier)
    data = body()
    status = data.get('status')
    if status not in ('processing', 'resolved', 'dismissed'):
        raise ApiError('无效处理状态')
    report.result = text(data, 'result', 5, 1000)
    report.status, report.handler_id = status, g.user.id
    audit('report_handle', identifier, report.result)
    notify(report.reporter_id, f'举报处理结果：{report.result}', '#/notifications')
    return {'data': {'message': '处理结果已记录并通知举报人'}}


@bp.get('/admin/announcements')
@require_user(admin=True)
def announcements():
    rows, page = paginate(select(Announcement).order_by(Announcement.created_at.desc()))
    return {'data': [dict(id=x.id, title=x.title, content=x.content, published=x.published) for x in rows], 'pagination': page}


@bp.post('/admin/announcements')
@require_user(admin=True)
def create_announcement():
    data = body()
    row = Announcement(title=text(data, 'title', 2, 100), content=text(data, 'content', 5, 5000), author_id=g.user.id)
    g.db.add(row)
    g.db.flush()
    audit('announcement_create', row.id, row.title)
    return {'data': {'id': row.id}}, 201


@bp.patch('/admin/announcements/<int:identifier>')
@require_user(admin=True)
def change_announcement(identifier):
    row, data = get_or_404(Announcement, identifier), body()
    if 'title' in data:
        row.title = text(data, 'title', 2, 100)
    if 'content' in data:
        row.content = text(data, 'content', 5, 5000)
    if 'published' in data:
        if not isinstance(data['published'], bool):
            raise ApiError('发布状态无效')
        row.published = data['published']
    audit('announcement_update', row.id, row.title)
    return {'data': {'message': '公告已更新'}}


@bp.get('/admin/statistics')
@require_user(admin=True)
def statistics():
    def count(model, *filters):
        return g.db.scalar(select(func.count()).select_from(model).where(*filters))
    days = integer(request.args.get('days', '30'), '统计天数', maximum=30)
    available = available_statement().with_only_columns(Item.id, Item.category_id).subquery()
    available_items = g.db.scalar(select(func.count()).select_from(available))
    amount = g.db.scalar(select(func.coalesce(func.sum(Order.amount), 0)).where(Order.status == 'completed'))
    categories = g.db.execute(select(Category.name, func.count(Item.id)).outerjoin(Item)
                             .group_by(Category.id, Category.name).order_by(Category.id)).all()
    available_categories = g.db.execute(select(Category.name, func.count(available.c.id))
                                      .outerjoin(available, available.c.category_id == Category.id)
                                      .group_by(Category.id, Category.name).order_by(Category.id)).all()
    return {'data': dict(users=count(User, User.role == 'student'), items=count(Item),
        pending_items=count(Item, Item.audit_status == 'pending'), orders=count(Order),
        available_items=available_items, reference_items=count(Item, Item.trade_status == RETAIL_REFERENCE_STATUS),
        completed_orders=count(Order, Order.status == 'completed'),
        open_reports=count(Report, Report.status.in_(('open', 'processing'))),
        disputed_orders=count(Order, Order.status == 'disputed'), completed_amount=str(amount),
        amount_note='成交金额按已完成订单的登记金额汇总',
        categories=[dict(name=n, count=c) for n, c in categories],
        available_categories=[dict(name=n, count=c) for n, c in available_categories],
        **completed_order_period(g.db, days))}


@bp.get('/admin/logs')
@require_user(admin=True)
def logs():
    stmt = select(AdminLog)
    if request.args.get('action'):
        stmt = stmt.where(AdminLog.action == request.args['action'])
    if request.args.get('target_id'):
        stmt = stmt.where(AdminLog.target_id == integer(request.args['target_id']))
    rows, page = paginate(stmt.order_by(AdminLog.id.desc()))
    return {'data': [dict(id=x.id, action=x.action, target_id=x.target_id, reason=x.reason,
        created_at=iso(x.created_at)) for x in rows], 'pagination': page}
