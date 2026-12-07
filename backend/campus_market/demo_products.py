"""Published product details and bundled photo credits for seeded demo items."""

import json
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit


DATA_DIR = Path(__file__).with_name('demo_products_data')
PHOTO_PREFIX = 'demo-product-'


@cache
def demo_products():
    entries = json.loads((DATA_DIR / 'manifest.json').read_text(encoding='utf-8'))
    for entry in entries:
        source = entry['source']
        urls = [source['url'], source.get('price_url')]
        for photo in entry['photos']:
            urls.extend([photo['url'], photo.get('license_url')])
        for url in urls:
            if url is None:
                continue
            address = urlsplit(url)
            if address.scheme != 'https' or not address.hostname:
                raise ValueError(f'演示商品来源链接必须使用 HTTPS：{entry["title"]}')
    return entries


def demo_photo_records(entry):
    for position, credit in enumerate(entry['photos']):
        suffix = f'-{position + 1}' if position else ''
        filename = f'{entry["key"]}{suffix}.jpg'
        yield filename, f'{PHOTO_PREFIX}{filename}', credit


@cache
def _products_by_photo():
    return {storage_key: (entry, credit) for entry in demo_products()
            for _, storage_key, credit in demo_photo_records(entry)}


def product_for_photo(storage_key):
    if storage_key.startswith(PHOTO_PREFIX):
        return _products_by_photo().get(storage_key)
    return None
