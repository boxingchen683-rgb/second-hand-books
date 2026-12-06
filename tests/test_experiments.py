import importlib.util
from pathlib import Path
from copy import deepcopy
import pytest

spec=importlib.util.spec_from_file_location('offline_evaluate',Path(__file__).resolve().parents[1]/'experiments'/'evaluate.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


def fixture():
    return {'data_kind':'synthetic','training_cutoff':'2026-09-10T00:00:00Z',
        'items':[{'id':i,'seller_id':9,'title':name,'description':name+'教材保存完整','category_id':1,
            'created_at':'2026-09-01T00:00:00Z'} for i,name in [(1,'Python编程'),(2,'Python算法')]],
        'events':[{'user_id':1,'item_id':1,'event_type':'favorite','event_key':'f1',
            'created_at':'2026-09-09T00:00:00Z'}],
        'queries':[{'at':'2026-09-11T00:00:00Z','user_id':1,'interests':[],
            'eligible_item_ids':[1,2],'positive_item_ids':[2]}]}


def test_offline_metrics_ignore_future_feedback():
    original=fixture();future=deepcopy(original)
    future['events'].append({'user_id':1,'item_id':2,'event_type':'purchase','event_key':'p2',
        'created_at':'2026-09-12T00:00:00Z'})
    report=module.evaluate(original,k=2)
    assert report==module.evaluate(future,k=2)
    assert all(row['precision']==.5 and row['recall']==1 and row['coverage']==1
        for row in report['results'].values())
    assert report['data_kind']=='synthetic'


def test_offline_rejects_impossible_historical_candidates():
    invalid=fixture();invalid['queries'][0]['eligible_item_ids']=[1]
    with pytest.raises(ValueError,match='正反馈'):
        module.evaluate(invalid)
