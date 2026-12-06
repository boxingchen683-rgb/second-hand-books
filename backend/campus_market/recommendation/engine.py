"""Offline-fitted TF-IDF and shrunk item cosine, with online user profiles."""
from datetime import datetime
from collections import defaultdict
import numpy as np
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def document(item):
    return f"{item['title']} {item['title']} {item['description']} 分类{item['category_id']}"


def aggregate(events, as_of):
    """Replay immutable events; revocations remove only their corresponding signal."""
    states = defaultdict(lambda: {'view': None, 'favorite': None, 'orders': {}, 'purchase': None})
    for e in sorted(events, key=lambda e: e['created_at']):
        if e['created_at'] >= as_of:
            continue
        s = states[(e['user_id'], e['item_id'])]
        kind, stamp = e['event_type'], e['created_at']
        if kind in ('view', 'favorite', 'purchase'):
            s[kind] = stamp
        elif kind == 'unfavorite':
            s['favorite'] = None
        elif kind == 'order':
            s['orders'][e['event_key'].split(':')[-1]] = stamp
        elif kind == 'order_cancelled':
            s['orders'].pop(e['event_key'].split(':')[-1], None)
    result = {}
    for key, s in states.items():
        signals = [(1, s['view']), (3, s['favorite']), (8, s['purchase'])]
        signals.extend((5, t) for t in s['orders'].values())
        scores = [weight * 2 ** (-(as_of-stamp).total_seconds()/86400/30) for weight, stamp in signals if stamp]
        if scores:
            result[key] = max(scores)
    return result


def scale(values):
    values = np.asarray(values, dtype=float)
    maximum = np.max(values) if len(values) else 0
    return values/maximum if maximum > 0 else np.zeros_like(values)


class HybridRecommender:
    def fit(self, items, events, as_of, neighbors=30):
        if not items:
            raise ValueError('至少需要一件已审核商品')
        self.version = as_of.strftime('%Y%m%dT%H%M%S')
        self.as_of = as_of
        self.items = {x['id']: x for x in items}
        self.ids = list(self.items)
        self.indices = {identifier: i for i, identifier in enumerate(self.ids)}
        self.vectorizer = TfidfVectorizer(analyzer='char', ngram_range=(2, 4), max_features=20000,
            min_df=1, sublinear_tf=True)
        self.content = self.vectorizer.fit_transform([document(x) for x in items])
        feedback = aggregate(events, as_of)
        users = {uid: i for i, uid in enumerate(sorted({uid for uid, _ in feedback}))}
        coordinates = [(users[u], self.indices[i], score) for (u, i), score in feedback.items() if i in self.indices]
        rows, cols, data = zip(*coordinates) if coordinates else ([], [], [])
        matrix = csr_matrix((data, (rows, cols)), shape=(len(users), len(items)), dtype=float)
        binary = matrix.copy()
        binary.data[:] = 1
        rr, cc, vv = [], [], []
        if matrix.shape[0]:
            # Block calculation avoids an N by N dense matrix for a large catalog.
            for start in range(0, len(items), 128):
                stop = min(start+128, len(items))
                cosine = cosine_similarity(matrix[:, start:stop].T, matrix.T, dense_output=False).tocsr()
                overlap = (binary[:, start:stop].T @ binary).tocsr()
                for local in range(stop-start):
                    row = cosine.getrow(local)
                    candidates = []
                    for index, value in zip(row.indices, row.data):
                        if index == start+local:
                            continue
                        count = float(overlap[local, index])
                        candidates.append((index, value*count/(count+3)))
                    for index, score in sorted(candidates, key=lambda x: -x[1])[:neighbors]:
                        rr.append(start+local); cc.append(index); vv.append(score)
        self.similarities = csr_matrix((vv, (rr, cc)), shape=(len(items), len(items)))
        self.feedback = feedback
        return self

    def rank(self, candidates, user_id, events, interests, as_of, strategy='hybrid', limit=12):
        if strategy not in ('hybrid', 'content', 'cf', 'popular'):
            raise ValueError('unknown recommendation strategy')
        if not candidates:
            return []
        feedback = aggregate(events, as_of)
        history = {item: score for (uid, item), score in feedback.items() if uid == user_id and item in self.indices}
        vectors = self.vectorizer.transform([document(x) for x in candidates])
        content = np.zeros(len(candidates))
        cf = np.zeros(len(candidates))
        if history:
            indices = [self.indices[i] for i in history]
            weights = np.array(list(history.values()))
            history_weight = weights.sum()
            profile = csr_matrix(weights.reshape(1, -1)) @ self.content[indices]
            content = cosine_similarity(profile, vectors).ravel()
            for pos, candidate in enumerate(candidates):
                index = self.indices.get(candidate['id'])
                if index is None:
                    continue
                sims = self.similarities[index, indices].toarray().ravel()
                cf[pos] = float(sims @ weights / history_weight)
        if interests:
            interest = np.array([1.0 if x['category_id'] in interests else 0 for x in candidates])
            content = 0.85*content+0.15*interest if history else interest
        popularity_map = defaultdict(float)
        for (_, identifier), score in feedback.items():
            popularity_map[identifier] += score
        popularity = np.array([np.log1p(popularity_map[x['id']]) for x in candidates])
        freshness = np.array([2**(-max(0, (as_of-x['created_at']).total_seconds())/86400/14) for x in candidates])
        components = np.vstack([scale(content), scale(cf), scale(popularity), scale(freshness)])
        weights = np.array([.4, .4, .1, .1] if len(history) >= 5 else [.65, .15, .1, .1])
        if strategy != 'hybrid':
            weights[:] = 0
            weights[{'content': 0, 'cf': 1, 'popular': 2}[strategy]] = 1
        weights *= (components.max(axis=1) > 0)
        if weights.sum() == 0:
            weights = np.array([0., 0., .5, .5]) * (components.max(axis=1) > 0)
        weights /= weights.sum() if weights.sum() else 1
        scores = weights @ components
        fallback_scores = (components[2] + components[3]) / 2
        results = []
        sort_key = lambda i: (-scores[i], -fallback_scores[i] if scores[i] == 0 else 0, -candidates[i]['id'])
        for index in sorted(range(len(candidates)), key=sort_key)[:limit]:
            contributions = weights*components[:, index]
            if scores[index] > 0:
                source = int(np.argmax(contributions))
            else:
                source = 2 if components[2, index] > components[3, index] else 3
            reasons = ['根据你的浏览、收藏或兴趣分类推荐', '根据相似物品的互动记录推荐', '校园近期热门', '最近发布，值得看看']
            results.append(dict(item_id=candidates[index]['id'], score=round(float(scores[index]), 6),
                reason=reasons[source], components={name: round(float(components[k, index]), 6)
                    for k, name in enumerate(('content', 'cf', 'popularity', 'freshness'))}))
        return results
