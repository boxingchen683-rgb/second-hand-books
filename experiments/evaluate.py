"""Evaluate explicit time-consistent candidate snapshots; never invent relevance."""
import argparse
import json
import math
import sys
from pathlib import Path
from datetime import datetime
from statistics import mean
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from campus_market.recommendation.engine import HybridRecommender


def timestamp(value):
    result=datetime.fromisoformat(value.replace('Z','+00:00'))
    if result.tzinfo:
        from datetime import timezone
        result=result.astimezone(timezone.utc).replace(tzinfo=None)
    return result


def evaluate(dataset,k=5):
    if dataset.get('data_kind') not in ('synthetic','consented_trial','public_licensed'):
        raise ValueError('必须明确 data_kind 数据性质')
    cutoff=timestamp(dataset['training_cutoff'])
    items=[{**x,'created_at':timestamp(x['created_at'])} for x in dataset['items']]
    by_id={x['id']:x for x in items}
    events=[{**x,'created_at':timestamp(x['created_at'])} for x in dataset['events']]
    train_items=[x for x in items if x['created_at']<cutoff]
    model=HybridRecommender().fit(train_items,[e for e in events if e['created_at']<cutoff],cutoff)
    reports={}
    for strategy in ['popular','content','cf','hybrid']:
        measurements=[];recommended=set();eligible_union=set()
        for query in dataset['queries']:
            at=timestamp(query['at'])
            if at<=cutoff:raise ValueError('测试时点必须晚于训练截止时点')
            eligible=set(query['eligible_item_ids']);positive=set(query['positive_item_ids'])
            if not positive or not positive<=eligible:raise ValueError('正反馈必须属于当时可交易候选集合')
            if any(i not in by_id or by_id[i]['created_at']>=at for i in eligible):
                raise ValueError('候选商品尚未发布或数据缺失')
            candidates=[by_id[i] for i in sorted(eligible)]
            if any(x['seller_id']==query['user_id'] for x in candidates):raise ValueError('候选不能包含自己的商品')
            predictions=model.rank(candidates,query['user_id'],[e for e in events if e['created_at']<at],
                query.get('interests',[]),at,strategy,k)
            ids=[x['item_id'] for x in predictions];hits=set(ids)&positive
            dcg=sum(1/math.log2(rank+2) for rank,i in enumerate(ids) if i in positive)
            ideal=sum(1/math.log2(rank+2) for rank in range(min(k,len(positive))))
            measurements.append({'precision':len(hits)/k,'recall':len(hits)/len(positive),
                'ndcg':dcg/ideal,'fill_rate':len(ids)/k})
            recommended.update(ids);eligible_union.update(eligible)
        if not measurements:raise ValueError('没有有效测试查询')
        reports[strategy]={name:round(mean(row[name] for row in measurements),6) for name in measurements[0]}
        reports[strategy]['coverage']=round(len(recommended)/len(eligible_union),6)
        reports[strategy]['queries']=len(measurements)
    return {'data_kind':dataset['data_kind'],'training_cutoff':dataset['training_cutoff'],'k':k,
        'warning':'模拟数据仅验证实验代码，不能证明真实用户收益' if dataset['data_kind']=='synthetic' else '结果仅适用于所采集样本与候选协议',
        'results':reports}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='基于历史候选快照的四组推荐比较')
    parser.add_argument('dataset',type=Path);parser.add_argument('--k',type=int,default=5)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.k<1:parser.error('K必须大于0')
    report=evaluate(json.loads(args.dataset.read_text(encoding='utf-8')),args.k)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('已保存比较结果，数据性质：'+report['data_kind'])
