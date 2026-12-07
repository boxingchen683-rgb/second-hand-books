"""Seed documented retail references into a fresh, isolated defense demo."""

import json
import shutil
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from campus_market.models import ImageAsset, Item, ItemLog, RETAIL_REFERENCE_STATUS, User


def seed_retail_references(db, upload_dir):
    catalog = Path(__file__).with_name('demo_catalog')
    manifest = json.loads((catalog / 'manifest.json').read_text(encoding='utf-8'))
    upload_dir.mkdir(parents=True, exist_ok=True)

    # The account owns the image records but cannot authenticate or receive orders.
    owner = User(username='retail_reference', nickname='公开零售资料', role='reference',
                 campus_id=1, password_hash='!')
    db.add(owner)
    db.flush()

    references = {}
    for entry in manifest['items']:
        reference = entry['reference']
        photo = reference['photo']
        for url in (reference['source_url'], reference.get('price_url', reference['source_url']),
                    photo['source_url'], photo['license_url']):
            address = urlsplit(url)
            if address.scheme != 'https' or not address.hostname:
                raise ValueError(f'零售资料链接必须使用 HTTPS：{entry["title"]}')

        item = Item(
            seller_id=owner.id, category_id=entry['category_id'], campus_id=1,
            title=entry['title'], description=entry['description'], price=Decimal(entry['price']),
            condition='零售参考', meetup_location='仅供浏览',
            audit_status='approved', trade_status=RETAIL_REFERENCE_STATUS,
        )
        db.add(item)
        db.flush()
        filename = f'{entry["key"]}.jpg'
        storage_key = f'retail-{filename}'
        # Bundled JPEGs enter the same local media path as seller uploads.
        shutil.copyfile(catalog / filename, upload_dir / storage_key)
        db.add(ImageAsset(owner_id=owner.id, item_id=item.id, storage_key=storage_key))
        db.add(ItemLog(
            item_id=item.id, audit_status=item.audit_status, trade_status=item.trade_status,
            reason='答辩商品资料导入',
            snapshot={'title': item.title, 'description': item.description, 'category_id': item.category_id,
                      'campus_id': item.campus_id, 'price': str(item.price), 'seller_id': owner.id},
        ))
        references[item.id] = {**reference, 'checked_on': manifest['checked_on']}
    return references
