"""Evaluate explicit time-consistent candidate snapshots; never invent relevance."""
import argparse
import json
import math
import sys
from pathlib import Path
from datetime import datetime
from statistics import mean
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from campus_market.recommendation.engine import HybridRecommender, aggregate


def timestamp(value):
    result=datetime.fromisoformat(value.replace('Z','+00:00'))
    if result.tzinfo:
        from datetime import timezone
        result=result.astimezone(timezone.utc).replace(tzinfo=None)
    return result


def evaluate(dataset,k=5,*,compare_confidence=False):
    if dataset.get('data_kind') not in ('synthetic','consented_trial','public_licensed'):
        raise ValueError('必须明确 data_kind 数据性质')
    cutoff=timestamp(dataset['training_cutoff'])
    items=[{**x,'created_at':timestamp(x['created_at'])} for x in dataset['items']]
    by_id={x['id']:x for x in items}
    events=[{**x,'created_at':timestamp(x['created_at'])} for x in dataset['events']]
    train_items=[x for x in items if x['created_at']<cutoff]
    if 'training_items' in dataset:
        train_items = [{**row, 'created_at': timestamp(row['created_at'])} for row in dataset['training_items']]
        if any(row['id'] not in by_id or row['created_at'] >= cutoff for row in train_items):
            raise ValueError('训练商品超出截止时点或缺少基础记录')
    model=HybridRecommender().fit(train_items,[e for e in events if e['created_at']<cutoff],cutoff)
    events_by_user = {}
    for event in events:
        events_by_user.setdefault(event['user_id'], []).append(event)
    queries = []
    for query in dataset['queries']:
        at = timestamp(query['at'])
        if at <= cutoff:
            raise ValueError('测试时点必须晚于训练截止时点')
        eligible = set(query['eligible_item_ids'])
        positive = set(query['positive_item_ids'])
        if not positive or not positive <= eligible:
            raise ValueError('正反馈必须属于当时可交易候选集合')
        if any(i not in by_id or by_id[i]['created_at'] >= at for i in eligible):
            raise ValueError('候选商品尚未发布或数据缺失')
        candidates = [by_id[i] for i in sorted(eligible)]
        if 'candidate_items' in query:
            candidates = [{**row, 'created_at': timestamp(row['created_at'])} for row in query['candidate_items']]
            if (len(candidates) != len(eligible) or {row['id'] for row in candidates} != eligible
                    or any(row['created_at'] != by_id[row['id']]['created_at'] or
                           row['seller_id'] != by_id[row['id']]['seller_id'] for row in candidates)):
                raise ValueError('商品历史版本与候选范围不一致')
        user = query['user_id']
        if any(row['seller_id'] == user for row in candidates):
            raise ValueError('候选不能包含自己的商品')
        history = aggregate(events_by_user.get(user, ()), at)
        prior = sum(identifier in model.indices for _, identifier in history)
        cohort = 'cold' if not prior else 'sparse' if prior < 5 else 'active'
        queries.append((query, at, eligible, positive, candidates, cohort))
    reports={}
    strategies = ['popular', 'content', 'cf', 'hybrid']
    if compare_confidence:
        strategies.append('hybrid_confidence')
    for strategy in strategies:
        measurements=[];recommended=set();eligible_union=set()
        cohort_rows = {}
        for query, at, eligible, positive, candidates, cohort in queries:
            predictions=model.rank(candidates,query['user_id'],events_by_user.get(query['user_id'], ()),
                query.get('interests',[]),at,strategy,k,trained_popularity=True)
            ids=[x['item_id'] for x in predictions];hits=set(ids)&positive
            dcg=sum(1/math.log2(rank+2) for rank,i in enumerate(ids) if i in positive)
            ideal=sum(1/math.log2(rank+2) for rank in range(min(k,len(positive))))
            row = {'precision':len(hits)/k,'recall':len(hits)/len(positive),
                   'ndcg':dcg/ideal,'fill_rate':len(ids)/k}
            measurements.append(row)
            cohort_rows.setdefault(cohort, []).append(row)
            recommended.update(ids);eligible_union.update(eligible)
        if not measurements:raise ValueError('没有有效测试查询')
        reports[strategy]={name:round(mean(row[name] for row in measurements),6) for name in measurements[0]}
        reports[strategy]['coverage']=round(len(recommended)/len(eligible_union),6)
        reports[strategy]['queries']=len(measurements)
        reports[strategy]['by_history'] = {
            name: {'queries': len(rows), 'ndcg': round(mean(row['ndcg'] for row in rows), 6),
                   'recall': round(mean(row['recall'] for row in rows), 6)}
            for name, rows in cohort_rows.items()
        }
    return {'data_kind':dataset['data_kind'],'training_cutoff':dataset['training_cutoff'],'k':k,
        'protocol': dataset.get('protocol', {}), 'users': len({case[0]['user_id'] for case in queries}),
        'warning':'模拟数据仅验证实验代码，不能证明真实用户收益' if dataset['data_kind']=='synthetic' else '结果仅适用于所采集样本与候选协议',
        'results':reports}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='基于历史候选快照比较推荐策略')
    parser.add_argument('dataset',type=Path);parser.add_argument('--k',type=int,default=5)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--compare-confidence',action='store_true',help='加入待验证的协同信号策略')
    args=parser.parse_args()
    if args.k<1:parser.error('K必须大于0')
    report=evaluate(json.loads(args.dataset.read_text(encoding='utf-8')),args.k,
                    compare_confidence=args.compare_confidence)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('已保存比较结果，数据性质：'+report['data_kind'])
