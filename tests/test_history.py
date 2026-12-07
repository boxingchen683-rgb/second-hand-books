import subprocess
import sys
from pathlib import Path


def test_historical_candidates_respect_time_and_exclude_sold_or_unavailable(tmp_path):
    experiment_dir = Path(__file__).resolve().parents[1] / 'experiments'
    command = r"""
from build_dataset import build_dataset
from demo_history import make_history
from evaluate import evaluate

history = make_history()
old = history['item_versions'][1]
history['item_versions'].append({**old, 'title': '后来修改的标题', 'at': '2026-11-25T00:00:00Z'})
data = build_dataset(history, cutoff='2026-11-10T00:00:00Z', window_start='2026-11-19T00:00:00Z',
                     window_end='2026-11-26T00:00:00Z', label='favorite')
assert len(data['queries']) == 48
assert data['protocol']['retained_positives'] == 48
for query in data['queries']:
    assert all(row['id'] % 18 for row in query['candidate_items'])
    assert all(row['title'] != '后来修改的标题' for row in query['candidate_items'])
assert set(evaluate(data, 5)['results']) == {'popular', 'content', 'cf', 'hybrid'}
"""
    subprocess.run([sys.executable, '-X', 'utf8', '-c', command], cwd=experiment_dir, check=True)
