"""Validate optional publishing fields and the ISBN format shared by search."""
import re
from unicodedata import normalize

from .common import ApiError


SPEC_KINDS = {'教材书籍': 'book', '数码设备': 'electronics'}
CODE_DASHES = str.maketrans(dict.fromkeys('‐‑‒–−', '-'))


def isbn_number(value):
    if not isinstance(value, str):
        return None
    number = re.sub(r'[\s-]+', '', normalize('NFKC', value).translate(CODE_DASHES)).upper()
    if re.fullmatch(r'97[89][0-9]{10}', number):
        total = sum(int(digit) * (1 if index % 2 == 0 else 3) for index, digit in enumerate(number))
        return number if total % 10 == 0 else None
    if re.fullmatch(r'[0-9]{9}[0-9X]', number):
        total = sum((10 if digit == 'X' else int(digit)) * (10 - index)
                    for index, digit in enumerate(number))
        return number if total % 11 == 0 else None
    return None


def clean_specifications(data, kind):
    if data is None or data == {}:
        return None
    fields = {'book': {'edition', 'isbns'}, 'electronics': {'model'}}.get(kind, set())
    if not isinstance(data, dict) or not data.keys() <= fields:
        raise ApiError('商品规格与所选分类不匹配')
    result = {}
    for field, limit, label in (('edition', 40, '版次'), ('model', 60, '型号')):
        if field in data:
            value = data[field]
            if not isinstance(value, str) or len(value.strip()) > limit:
                raise ApiError(f'{label}最多{limit}个字符')
            if value.strip():
                result[field] = value.strip()
    if 'isbns' in data:
        values = data['isbns']
        if not isinstance(values, list) or len(values) > 6:
            raise ApiError('可填写最多6个ISBN')
        numbers = [isbn_number(value) for value in values]
        if None in numbers:
            raise ApiError('ISBN校验未通过，请核对书号')
        if numbers:
            result['isbns'] = list(dict.fromkeys(numbers))
    return result or None
