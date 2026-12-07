"""Rank campus listings by the same normalized text on SQLite and MySQL."""

import re
from unicodedata import normalize

from .models import Item
from .product_specs import CODE_DASHES, isbn_number


ALIASES = {
    '高数': ('高数', '高等数学'),
    '高等数学': ('高等数学', '高数'),
    '计组': ('计组', '计算机组成原理'),
    '计算机组成原理': ('计算机组成原理', '计组'),
}

COMPOUND_WORDS = re.compile('|'.join(sorted((*ALIASES, '同济', '教材'), key=len, reverse=True)))
ISBN_TOKEN = re.compile(
    r'(?<![a-z0-9])(?:isbn(?:-1[03])? *:? *)?'
    r'(97[89](?:[ -]?[0-9]){10}|[0-9](?:[ -]?[0-9]){8}[ -]?[0-9x])(?![a-z0-9])')
MODEL_TOKEN = re.compile(
    r'(?<![a-z0-9])(?:(?:wh|ka|nr|k|m) +(?=[0-9]))?[a-z0-9]+(?: *- *[a-z0-9]+)*(?![a-z0-9])')


def normal_text(value):
    return ' '.join(normalize('NFKC', value).casefold().split())


def model_code(value):
    compact = value.replace(' ', '').replace('-', '')
    if any(char.isascii() and char.isdigit() for char in compact) and any('a' <= char <= 'z' for char in compact):
        return compact
    return None


def extract_codes(value, pattern, canonicalize):
    codes = set()

    def collect(match):
        code = canonicalize(match.group(1) if pattern is ISBN_TOKEN else match.group())
        if code is None:
            return match.group()
        codes.add(code)
        return ' '

    return pattern.sub(collect, value.translate(CODE_DASHES)), codes


def query_terms(query):
    remainder, isbns = extract_codes(query, ISBN_TOKEN, isbn_number)
    remainder, models = extract_codes(remainder, MODEL_TOKEN, model_code)
    words = []
    for word in remainder.split():
        pieces = COMPOUND_WORDS.findall(word)
        words.extend(pieces if len(pieces) > 1 and ''.join(pieces) == word else (word,))
    return [ALIASES.get(word, (word,)) for word in dict.fromkeys(words)], isbns, models


def relevance(title, description, query, terms):
    title_hits = 0
    for variants in terms:
        if any(term in title for term in variants):
            title_hits += 1
        elif not any(term in description for term in variants):
            return None
    # Stable ties retain the database's newest-first order.
    return title == query, query in title, title_hits, query in description


def search_page(db, catalog, query, order_by, *, by_relevance, page, size):
    terms, isbn_query, model_query = query_terms(query)
    offset = (page - 1) * size
    documents = catalog.with_only_columns(Item.id, Item.title, Item.description, Item.specifications).order_by(*order_by)
    matches = []
    for identifier, title, description, specifications in db.execute(documents):
        specs = specifications or {}
        title = normal_text(title)
        details = normal_text(' '.join((description, specs.get('edition', ''), specs.get('model', ''))))
        score = relevance(title, details, query, terms)
        if score is not None:
            exact = 0
            if isbn_query:
                book_numbers = set(specs.get('isbns', []))
                if not isbn_query <= book_numbers | extract_codes(f'{title} {details}', ISBN_TOKEN, isbn_number)[1]:
                    continue
                exact += len(isbn_query & book_numbers)
            if model_query:
                primary = extract_codes(normal_text(specs.get('model', '')), MODEL_TOKEN, model_code)[1]
                # An explicit model is authoritative. Old records can match exact codes in their existing text.
                known = primary or extract_codes(f'{title} {details}', MODEL_TOKEN, model_code)[1]
                if not model_query <= known:
                    continue
                exact += len(model_query & primary)
            matches.append((identifier, (score[0], exact, *score[1:])))
            if not by_relevance and len(matches) > offset + size:
                break
    if by_relevance:
        matches.sort(key=lambda match: match[1], reverse=True)
    selected = [identifier for identifier, _ in matches[offset:offset + size]]
    items = {item.id: item for item in db.scalars(catalog.where(Item.id.in_(selected)))} if selected else {}
    return [items[identifier] for identifier in selected if identifier in items], {
        'page': page, 'page_size': size, 'has_more': len(matches) > offset + size,
    }
