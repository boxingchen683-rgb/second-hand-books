"""Create a deterministic simulated history for the defense and rehearsal."""

import argparse
import json
import random
from datetime import datetime, timedelta
from pathlib import Path


TOPICS = ('高等数学教材', '蓝牙耳机', '桌面台灯', '轻量羽毛球拍', '尤克里里', '宿舍收纳盒')


def make_history(seed=20261207):
    randomizer = random.Random(seed)
    beginning = datetime(2026, 11, 1)

    def stamp(days, minutes=0):
        return (beginning + timedelta(days=days, minutes=minutes)).isoformat(timespec='seconds') + 'Z'

    history = {'data_kind': 'synthetic', 'item_versions': [], 'seller_states': [],
               'events': [], 'query_points': []}
    for category, topic in enumerate(TOPICS, 1):
        seller_id = 200 + category
        history['seller_states'].append({'seller_id': seller_id, 'status': 'active', 'at': stamp(0)})
        for index in range(18):
            identifier = (category - 1) * 18 + index + 1
            version = dict(id=identifier, seller_id=seller_id, category_id=category,
                           title=f'{topic} 校园模拟样例 {index + 1}',
                           description=f'{topic}，用于复现推荐算法，校内公共地点交接。',
                           created_at=stamp(0, index), at=stamp(0, index),
                           audit_status='approved', trade_status='available')
            history['item_versions'].append(version)
            if index == 17:
                history['item_versions'].append({**version, 'at': stamp(12), 'trade_status': 'off_shelf'})

    def event(user, item, kind, at):
        events = history['events']
        events.append(dict(user_id=user, item_id=item, event_type=kind, created_at=at,
                           event_key=f'synthetic:{len(events) + 1}'))

    for user in range(1, 49):
        category = (user - 1) % len(TOPICS) + 1
        primary = (category - 1) * 18
        # Other users may already know evaluation items, while the target user's
        # own future feedback remains held out.
        prior = randomizer.sample(range(1, 18), [0, 3, 6][(user - 1) // 6 % 3])
        saved = {primary + offset for index, offset in enumerate(prior) if index % 2}
        bought = set()
        for index, offset in enumerate(prior):
            event(user, primary + offset, 'favorite' if index % 2 else 'view', stamp(3 + index, user))
        for time_index, time in enumerate((11, 20)):
            history['query_points'].append(dict(user_id=user, at=stamp(time, user), interests=[category]))
            other = ((category + user) % len(TOPICS)) * 18
            range_start = 11 + time_index * 3
            home = other if randomizer.random() < .25 else primary
            choices = [home + value for value in range(range_start, range_start + 3)
                       if home + value not in saved | bought]
            if not choices:
                choices = [primary + value for value in range(1, 18) if primary + value not in saved | bought]
            favorite = randomizer.choice(choices)
            saved.add(favorite)
            event(user, favorite, 'favorite', stamp(time + 1, user))
            if user % 2:
                purchase = primary + randomizer.randrange(range_start, range_start + 3)
                bought.add(purchase)
                event(user, purchase, 'purchase', stamp(time + 1, user + 60))
    return history


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--seed', type=int, default=20261207)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(make_history(args.seed), ensure_ascii=False), encoding='utf-8')
