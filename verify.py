"""Offline consistency checks for the saved workflow and evaluation summary."""
import ast
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify():
    source = (ROOT/'reference'/'healthflow_score.py').read_text()
    ast.parse(source)
    require('XGBClassifier' in source and 'GroupShuffleSplit' in source, 'Unexpected scoring revision')
    graph = json.loads((ROOT/'reference'/'workflow.asl.json').read_text())
    states = graph['States']
    pending, visited = [graph['StartAt']], set()
    while pending:
        name = pending.pop()
        if name in visited:
            continue
        visited.add(name)
        state = states[name]
        pending.extend(state[k] for k in ('Next', 'Default') if k in state)
        for k in ('Choices', 'Catch'):
            pending.extend(choice['Next'] for choice in state.get(k, []))
    require(visited == set(states), 'Unreachable states')
    require(states['RunReadmissionScript']['Next'] == 'StartDashboardRefresh', 'Refresh path changed')
    require('RowsDropped' in str(states['DashboardRefreshComplete']), 'Missing drop check')
    result = json.loads((ROOT/'results.json').read_text())
    h, dashboard = result['holdout'], result['dashboard']
    require(h['overlapping_patients'] == 0, 'Patients appear on both sides')
    require(h['train_rows'] + h['test_rows'] == dashboard['prediction_rows'], 'Check split sizes')
    require(dashboard['prediction_rows'] == dashboard['dashboard_rows'] == 10201, 'Row count mismatch')
    require(dashboard['refresh_dropped'] == dashboard['mismatches'] == 0, 'Reconciliation failed')
    full = dashboard['full_data_confusion_matrix']
    require(sum(full.values()) == dashboard['dashboard_rows'], 'Full-data total mismatch')
    require(full['tp'] + full['fn'] == dashboard['actual_positive'], 'Actual count mismatch')
    require(full['tp'] + full['fp'] == dashboard['predicted_positive'], 'Prediction count mismatch')
    for row in h['comparison']:
        tp, tn, fp, fn = (row[k] for k in ('tp', 'tn', 'fp', 'fn'))
        require(tp + tn + fp + fn == h['test_rows'], 'Check confusion matrix')
        require(math.isclose((tp + tn)/h['test_rows'], row['accuracy']), 'Check accuracy')
        require(math.isclose(tp/(tp + fn), row['recall']), 'Check recall')
        if tp + fp:
            require(math.isclose(tp/(tp + fp), row['precision']), 'Check precision')
    candidates = [x for x in h['comparison'] if x['model'] in ('Logistic regression','XGBoost')]
    require(len(candidates) == 2, 'Comparison incomplete')
    winner = max(candidates, key=lambda x: x[h['selection_metric']])
    require(winner['model'] == h['selected_model'], 'Model selection mismatch')
    print(f"{len(visited)} reachable states. {h['test_rows']:,} holdout encounters, "
          f"{h['test_patients']} holdout patients, no patient overlap reported.")
    print(f"Selected {winner['model']}. Recorded average precision {winner['average_precision']:.4f}.")
    print(f"{dashboard['dashboard_rows']:,} rows after refitting, no mismatches or dropped rows reported.")


if __name__ == '__main__':
    verify()
