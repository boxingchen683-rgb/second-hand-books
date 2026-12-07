"""Run fixed, hand-labeled search cases against either project source copy."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


CASES = [
    ('同济 高数', [1, 2], {}), ('高数', [1, 2], {}), ('高等数学', [1, 2], {}),
    ('同济版高等数学', [1], {}), ('同济 高数', [2, 1], {'sort': 'price_asc'}),
    ('同济 高数', [2], {'max_price': '15'}), ('同济 高数', [1], {'max_price': '25', 'min_price': '20'}),
    ('同济 高数', [1], {'category_id': 1}), ('同济 高数', [2], {'campus_id': 2}),
    ('同济 高数', [1], {'page_size': 1}), ('同济 高数', [2], {'page_size': 1, 'page': 2}),
    ('高数 羽毛球', [], {}), ('Python 编程', [3], {}), ('Ｐｙｔｈｏｎ', [3], {}),
    ('PYTHON', [3], {}), ('计算机组成原理', [4, 5], {}), ('计组', [5, 4], {}),
    ('USB-C', [6], {}), ('ｕｓｂ－ｃ', [6], {}), ('键盘 USB-C', [6], {}),
    ('蓝牙 耳机', [7], {}), ('仅有备注', [7], {}), ('100% 全新', [8], {}),
    ('100_', [], {}), ('稀有黑胶唱片', [], {}), ('未审核教材', [], {}),
    ('卖家停用商品', [], {}), ('已售用书', [], {}), ('　高数　 同济  ', [1, 2], {}),
    ('羽毛球', [9], {'condition': '轻微使用'}),
]


def compare(source, output):
    from datetime import datetime, timedelta
    from sqlalchemy import insert

    sys.path.insert(0, str(source / 'backend'))
    from campus_market.app import create_app
    from campus_market.models import Base, Campus, Category, Item, User

    with TemporaryDirectory(prefix='search-cases-', dir=output.parent) as folder:
        fixture = Path(folder)
        app = create_app({'TESTING': True, 'DATABASE_URL': f'sqlite:///{fixture / "search.db"}'})
        engine = app.extensions['engine']
        Base.metadata.create_all(engine)
        items = [
            ('同济版高等数学教材', '西区课程原版教材', 24, 1, 1, 1, 'approved', 'available'),
            ('课堂练习册', '适合同济高等数学，附习题', 12, 2, 2, 1, 'approved', 'available'),
            ('Python 编程教材', '附程序设计练习', 26, 1, 1, 1, 'approved', 'available'),
            ('计算机组成原理', '教材内页完整', 30, 1, 1, 1, 'approved', 'available'),
            ('计组课堂笔记', '整理的知识点练习', 16, 1, 1, 1, 'approved', 'available'),
            ('机械键盘 ＵＳＢ－Ｃ', '附连接线', 63, 2, 1, 1, 'approved', 'available'),
            ('蓝牙降噪耳机', '仅有备注：附耳套', 49, 2, 2, 1, 'approved', 'available'),
            ('100% 全新笔记本', '空白款', 15, 1, 1, 1, 'approved', 'available'),
            ('羽毛球拍', '有使用痕迹', 32, 2, 1, 1, 'approved', 'available'),
            ('未审核教材', '等待审核的高数同济教材', 10, 1, 1, 1, 'pending', 'available'),
            ('卖家停用商品', '仅验证停用状态', 10, 1, 1, 2, 'approved', 'available'),
            ('已售用书', '用于验证已售不可检索', 10, 1, 1, 1, 'approved', 'sold'),
        ]
        with app.extensions['session_factory']() as db:
            db.add_all([Campus(id=1, name='北区'), Campus(id=2, name='南区'),
                        Category(id=1, name='教材'), Category(id=2, name='其他')])
            db.flush()
            db.add_all([User(id=i, username=f'fixture_{i}', nickname='检索样例', campus_id=1,
                             password_hash='fixture', status=status) for i, status in [(1, 'active'), (2, 'disabled')]])
            db.flush()
            db.execute(insert(Item), [
                dict(id=i, title=title, description=description, price=price, category_id=category,
                     campus_id=campus, seller_id=seller, audit_status=audit, trade_status=trade,
                     condition='轻微使用', meetup_location='图书馆',
                     created_at=datetime(2026, 11, 20) - timedelta(minutes=i))
                for i, (title, description, price, category, campus, seller, audit, trade) in enumerate(items, 1)
            ])
            db.commit()
        client = app.test_client()
        rows = []
        for query, expected, options in CASES:
            response = client.get('/api/v1/items', query_string={'q': query, 'sort': 'relevance', **options})
            received = [row['id'] for row in response.get_json()['data']]
            rows.append(dict(query=query, filters=options, expected=expected, received=received,
                             status=response.status_code, passed=received == expected))
        engine.dispose()
    report = {'data_kind': 'synthetic', 'total': len(rows), 'passed': sum(row['passed'] for row in rows),
              'cases': rows}
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"{report['passed']} / {report['total']}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    path = args.output.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    compare(args.source.resolve(), path)
