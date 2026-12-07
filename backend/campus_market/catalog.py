import secrets
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from flask import Blueprint, g, request, current_app, send_from_directory
from sqlalchemy import select, func
from PIL import Image, ImageOps, UnidentifiedImageError
from .models import Item, User, Category, Campus, ImageAsset, Favorite, Review, Setting, RETAIL_REFERENCE_STATUS, now
from .common import (ApiError, body, text, money, integer, get_or_404,
                     require_user, paginate, pagination_params, iso, log_item, record_event)
from .demo_products import product_for_photo
from .product_specs import SPEC_KINDS, clean_specifications
from .search import normal_text, search_page

bp = Blueprint('catalog', __name__)
CONDITIONS = {'全新', '几乎全新', '轻微使用', '明显使用'}


def available_statement(*, include_references=False):
    statuses = ('available', RETAIL_REFERENCE_STATUS) if include_references else ('available',)
    return select(Item).join(User, User.id == Item.seller_id).where(
        Item.audit_status == 'approved', Item.trade_status.in_(statuses), User.status == 'active')


def card_data(item, seller, category, campus, images, favorite):
    image_links = []
    demo_product = None
    for image in images:
        link = {'id': image.id, 'url': f'/api/v1/media/{image.storage_key}'}
        photo_record = product_for_photo(image.storage_key)
        if photo_record:
            product, link['credit'] = photo_record
            if product['title'] == item.title and product['description'] == item.description:
                demo_product = product
        image_links.append(link)
    data = dict(id=item.id, title=item.title, price=str(item.price), condition=item.condition,
        category_id=item.category_id, category=category, campus_id=item.campus_id, campus=campus,
        seller={'id': seller.id, 'nickname': seller.nickname, 'status': seller.status},
        images=image_links,
        audit_status=item.audit_status, trade_status=item.trade_status,
        created_at=iso(item.created_at), is_favorite=favorite, meetup_location=item.meetup_location,
        specifications=item.specifications or {})
    reference = current_app.config.get('RETAIL_REFERENCES', {}).get(item.id)
    if reference:
        data['retail_reference'] = reference
    if demo_product:
        data['demo_source'] = demo_product['source']
    return data


def item_cards(items):
    if not items:
        return []
    ids = [item.id for item in items]
    # Enrich one page at a time so query count does not grow with each card.
    metadata = {identifier: (seller, category, campus) for identifier, seller, category, campus in
                g.db.execute(select(Item.id, User, Category.name, Campus.name)
                             .join(User, Item.seller_id == User.id)
                             .join(Category, Item.category_id == Category.id)
                             .join(Campus, Item.campus_id == Campus.id).where(Item.id.in_(ids)))}
    images = defaultdict(list)
    for image in g.db.scalars(select(ImageAsset).where(ImageAsset.item_id.in_(ids))
                              .order_by(ImageAsset.item_id, ImageAsset.position, ImageAsset.id)):
        images[image.item_id].append(image)
    favorites = set(g.db.scalars(select(Favorite.item_id).where(
        Favorite.user_id == g.user.id, Favorite.item_id.in_(ids)))) if g.user else set()
    return [card_data(item, *metadata[item.id], images[item.id], item.id in favorites) for item in items]


def item_dict(item, *, detail=False):
    result = item_cards([item])[0]
    if detail:
        result['description'] = item.description
        result['audit_reason'] = item.audit_reason if g.user and (g.user.id == item.seller_id or g.user.role == 'admin') else ''
        rating, count = g.db.execute(select(func.avg(Review.rating), func.count(Review.id)).where(
            Review.reviewee_id == item.seller_id, Review.visible == True)).one()
        result['seller'].update(rating=round(float(rating), 1) if rating else None, review_count=count)
    return result


def accessible(item):
    if g.user and (g.user.id == item.seller_id or g.user.role == 'admin'):
        return True
    seller = g.db.get(User, item.seller_id)
    return item.audit_status == 'approved' and item.trade_status != 'off_shelf' and seller.status == 'active'


@bp.get('/meta')
def meta():
    return {'data': {'categories': [{'id': x.id, 'name': x.name, 'spec_kind': SPEC_KINDS.get(x.name)}
                                    for x in g.db.scalars(select(Category).order_by(Category.id))],
        'campuses': [{'id': x.id, 'name': x.name} for x in g.db.scalars(select(Campus))],
        'conditions': ['全新', '几乎全新', '轻微使用', '明显使用'],
        'demo': bool(g.db.get(Setting, 'data_mode') and g.db.get(Setting, 'data_mode').value == 'demo')}}


@bp.get('/items')
def items():
    kind = request.args.get('kind', 'all')
    if kind not in ('all', 'trade', 'reference'):
        raise ApiError('请选择有效的商品类型')
    stmt = available_statement(include_references=kind != 'trade')
    if kind == 'reference':
        stmt = stmt.where(Item.trade_status == RETAIL_REFERENCE_STATUS)
    for key in ('category_id', 'campus_id'):
        if request.args.get(key):
            stmt = stmt.where(getattr(Item, key) == integer(request.args[key]))
    if request.args.get('condition'):
        stmt = stmt.where(Item.condition == request.args['condition'])
    minimum = money(request.args['min_price']) if request.args.get('min_price') else None
    maximum = money(request.args['max_price']) if request.args.get('max_price') else None
    if minimum is not None and maximum is not None and minimum > maximum:
        raise ApiError('最低价格不能高于最高价格')
    if minimum is not None:
        stmt = stmt.where(Item.price >= minimum)
    if maximum is not None:
        stmt = stmt.where(Item.price <= maximum)
    query = normal_text(request.args.get('q', '')[:100])
    ordering = {'newest': Item.created_at.desc(), 'price_asc': Item.price.asc(), 'price_desc': Item.price.desc()}
    sort = request.args.get('sort', 'relevance' if query else 'newest')
    if sort not in ordering and sort != 'relevance':
        raise ApiError('不支持的排序方式')
    order_by = (ordering.get(sort, Item.created_at.desc()), Item.id.desc())
    if query:
        current_page, size = pagination_params()
        rows, page = search_page(g.db, stmt, query, order_by, by_relevance=sort == 'relevance',
                                 page=current_page, size=size)
    else:
        rows, page = paginate(stmt.order_by(*order_by))
    return {'data': item_cards(rows), 'pagination': page}


@bp.get('/items/<int:identifier>')
def detail(identifier):
    item = get_or_404(Item, identifier)
    if not accessible(item):
        raise ApiError('该商品暂不可查看', 404, 'not_found')
    return {'data': item_dict(item, detail=True)}


@bp.get('/me/items')
@require_user
def my_items():
    rows, page = paginate(select(Item).where(Item.seller_id == g.user.id).order_by(Item.created_at.desc()))
    return {'data': [item_dict(x, detail=True) for x in rows], 'pagination': page}


def fill_item(item, data):
    item.title = text(data, 'title', 2, 100)
    item.description = text(data, 'description', 10, 3000)
    item.price = money(data.get('price'))
    category = get_or_404(Category, integer(data.get('category_id')))
    if 'specifications' in data or category.id != item.category_id:
        item.specifications = clean_specifications(data.get('specifications'), SPEC_KINDS.get(category.name))
    item.category_id = category.id
    item.campus_id = get_or_404(Campus, integer(data.get('campus_id'))).id
    item.condition = text(data, 'condition', 1, 20)
    if item.condition not in CONDITIONS:
        raise ApiError('请选择有效成色')
    item.meetup_location = text(data, 'meetup_location', 2, 120)
    ids = data.get('image_ids', [])
    if not isinstance(ids, list) or len(ids) > 6:
        raise ApiError('每件商品最多6张图片')
    ids = list(dict.fromkeys(integer(x) for x in ids))
    for existing in g.db.scalars(select(ImageAsset).where(ImageAsset.item_id == item.id)) if item.id else []:
        existing.item_id = None
    g.db.flush()
    for position, identifier in enumerate(ids):
        asset = get_or_404(ImageAsset, identifier)
        if asset.owner_id != g.user.id or asset.item_id not in (None, item.id):
            raise ApiError('不能使用其他人的图片', 403, 'forbidden')
        asset.item_id, asset.position = item.id, position


@bp.post('/items')
@require_user
def create_item():
    data = body()
    item = Item(seller_id=g.user.id)
    # Validate before attaching to the session to avoid premature flush of missing fields.
    fill_item(item, {**data, 'image_ids': []})
    g.db.add(item)
    g.db.flush()
    fill_item(item, data)
    log_item(item, '保存草稿', g.user.id)
    return {'data': item_dict(item, detail=True)}, 201


@bp.patch('/items/<int:identifier>')
@require_user
def edit_item(identifier):
    item = g.db.scalar(select(Item).where(Item.id == identifier).with_for_update())
    if not item:
        raise ApiError('商品不存在', 404)
    if item.seller_id != g.user.id:
        raise ApiError('只能编辑自己的商品', 403)
    if item.trade_status in ('reserved', 'sold') or item.audit_status == 'blocked':
        raise ApiError('该状态下不能编辑商品', 409)
    fill_item(item, body())
    item.audit_status, item.audit_reason = 'draft', ''
    item.version += 1
    log_item(item, '修改后需重新审核', g.user.id)
    return {'data': item_dict(item, detail=True)}


@bp.post('/items/<int:identifier>/submit')
@require_user
def submit_item(identifier):
    item = g.db.scalar(select(Item).where(Item.id == identifier).with_for_update())
    if not item or item.seller_id != g.user.id:
        raise ApiError('商品不存在或无权操作', 404)
    if item.audit_status == 'pending' and item.trade_status == 'available':
        return {'data': item_dict(item, detail=True)}
    if item.audit_status not in ('draft', 'rejected') or item.trade_status in ('reserved', 'sold'):
        raise ApiError('商品当前不能提交审核', 409)
    item.audit_status, item.trade_status = 'pending', 'available'
    log_item(item, '提交审核', g.user.id)
    return {'data': item_dict(item, detail=True)}


@bp.post('/items/<int:identifier>/off-shelf')
@require_user
def off_shelf(identifier):
    item = g.db.scalar(select(Item).where(Item.id == identifier).with_for_update())
    if not item or item.seller_id != g.user.id:
        raise ApiError('商品不存在或无权操作', 404)
    if item.trade_status in ('reserved', 'sold'):
        raise ApiError('预约中或已成交商品不能下架', 409)
    item.trade_status = 'off_shelf'
    log_item(item, '卖家下架', g.user.id)
    return {'data': item_dict(item)}


@bp.post('/images')
@require_user
def upload_image():
    file = request.files.get('file')
    if not file:
        raise ApiError('请选择图片')
    raw = file.read(5*1024*1024+1)
    if len(raw) > 5*1024*1024:
        raise ApiError('单张图片不能超过5MB')
    try:
        with Image.open(BytesIO(raw)) as source:
            if source.format not in ('JPEG', 'PNG', 'WEBP') or source.width*source.height > 20_000_000:
                raise ApiError('仅支持不超过2000万像素的JPG、PNG、WebP图片')
            source.load()
            image = ImageOps.exif_transpose(source).convert('RGB')
            image.thumbnail((1600, 1600))
            key = secrets.token_hex(20)+'.jpg'
            folder = Path(current_app.config['UPLOAD_DIR'])
            folder.mkdir(parents=True, exist_ok=True)
            image.save(folder/key, 'JPEG', quality=85)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ApiError('图片内容无法识别')
    asset = ImageAsset(owner_id=g.user.id, storage_key=key)
    g.db.add(asset)
    g.db.flush()
    return {'data': {'id': asset.id, 'url': f'/api/v1/media/{key}'}}, 201


@bp.get('/media/<key>')
def media(key):
    asset = g.db.scalar(select(ImageAsset).where(ImageAsset.storage_key == key))
    if not asset or not (g.user and (g.user.id == asset.owner_id or g.user.role == 'admin')):
        if not asset or not asset.item_id or not accessible(g.db.get(Item, asset.item_id)):
            raise ApiError('图片不存在', 404)
    return send_from_directory(current_app.config['UPLOAD_DIR'], key, mimetype='image/jpeg')


@bp.post('/events')
@require_user
def event():
    data = body()
    item = get_or_404(Item, integer(data.get('item_id')))
    if not accessible(item):
        raise ApiError('商品不可见', 404)
    kind = data.get('event_type')
    if kind not in ('view', 'exposure'):
        raise ApiError('客户端只可上报浏览或曝光，交易信号由服务端记录')
    if item.seller_id != g.user.id:
        # One effective signal per user/item/day. Client cannot forge purchases.
        record_event(g.user.id, item.id, kind, f'{kind}:{g.user.id}:{item.id}:{now().date()}')
    return {'data': {'recorded': True}}
