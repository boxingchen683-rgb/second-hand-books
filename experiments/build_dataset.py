"""Build point-in-time recommendation candidates from explicit history records."""

import argparse
import json
from bisect import bisect_left
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from evaluate import timestamp


SNAPSHOT_FIELDS = ('id', 'seller_id', 'category_id', 'title', 'description', 'created_at')
CANDIDATE_LIMIT = 500


def timelines(records, field):
    grouped = defaultdict(list)
    for row in records:
        grouped[row[field]].append((timestamp(row['at']), row.get('revision', 0), row))
    for entries in grouped.values():
        entries.sort(key=lambda entry: entry[:2])
    return grouped


def snapshot_at(entries, at):
    index = bisect_left(entries, at, key=lambda entry: entry[0])
    return entries[index - 1][2] if index else None


def item_record(version):
    return {field: version[field] for field in SNAPSHOT_FIELDS}


def build_dataset(history, *, cutoff, window_start, window_end, label, hours=48):
    if label not in ('favorite', 'purchase') or hours <= 0:
        raise ValueError('评测标签必须为收藏或购买，标签窗口须为正数')
    start, end = timestamp(window_start), timestamp(window_end)
    cutoff_at, horizon = timestamp(cutoff), timedelta(hours=hours)
    if not cutoff_at <= start < end or start + horizon > end:
        raise ValueError('评测时间窗必须在训练截止之后并容纳完整标签窗口')
    item_versions = timelines(history['item_versions'], 'id')
    seller_versions = timelines(history['seller_states'], 'seller_id')
    events = history['events']
    by_user = defaultdict(list)
    for event in events:
        by_user[event['user_id']].append((timestamp(event['created_at']), event))
    training_versions = [snapshot_at(versions, cutoff_at) for versions in item_versions.values()]
    train_items = [item_record(row) for row in training_versions if row and row['audit_status'] == 'approved'
                   and timestamp(row['created_at']) < cutoff_at]
    counts = dict(points=0, with_positive=0, positive_events=0, eligible_positives=0, retained_positives=0)
    queries = []
    for point in history['query_points']:
        at, user_id = timestamp(point['at']), point['user_id']
        if at <= cutoff_at or at < start or at + horizon > end:
            continue
        counts['points'] += 1
        prior_purchases = {event['item_id'] for stamp, event in by_user[user_id]
                           if stamp < at and event['event_type'] == 'purchase'}
        positive = {event['item_id'] for stamp, event in by_user[user_id]
                    if at <= stamp < at + horizon and event['event_type'] == label}
        counts['positive_events'] += len(positive)
        if not positive:
            continue
        counts['with_positive'] += 1
        available = []
        for item_id, versions in item_versions.items():
            item = snapshot_at(versions, at)
            if not item or item['seller_id'] == user_id or item_id in prior_purchases:
                continue
            seller = snapshot_at(seller_versions[item['seller_id']], at)
            if (seller and seller['status'] == 'active' and item['audit_status'] == 'approved'
                    and item['trade_status'] == 'available' and timestamp(item['created_at']) < at):
                available.append(item)
        available.sort(key=lambda row: (timestamp(row['created_at']), row['id']), reverse=True)
        counts['eligible_positives'] += len({row['id'] for row in available} & positive)
        candidates = available[:CANDIDATE_LIMIT]
        matched = {row['id'] for row in candidates} & positive
        counts['retained_positives'] += len(matched)
        if matched:
            queries.append({**point, 'eligible_item_ids': [row['id'] for row in candidates],
                            'positive_item_ids': sorted(matched),
                            'candidate_items': [item_record(row) for row in candidates]})
    return {'data_kind': history['data_kind'], 'training_cutoff': cutoff,
            'items': [item_record(versions[0][2]) for versions in item_versions.values()],
            'training_items': train_items, 'events': events, 'queries': queries,
            'protocol': {'label': label, 'start': window_start, 'end': window_end,
                         'horizon_hours': hours, 'candidate_limit': CANDIDATE_LIMIT, **counts}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('history', type=Path)
    parser.add_argument('--cutoff', required=True)
    parser.add_argument('--start', required=True)
    parser.add_argument('--end', required=True)
    parser.add_argument('--label', required=True, choices=('favorite', 'purchase'))
    parser.add_argument('--hours', type=int, default=48)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    dataset = build_dataset(json.loads(args.history.read_text(encoding='utf-8')), cutoff=args.cutoff,
                            window_start=args.start, window_end=args.end, label=args.label, hours=args.hours)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(dataset, ensure_ascii=False), encoding='utf-8')
    print(f"查询 {len(dataset['queries'])} 条，协议 {dataset['protocol']}")


if __name__ == '__main__':
    main()
