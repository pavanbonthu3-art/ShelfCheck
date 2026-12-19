"""Walk-forward ranking. Run from the project root."""
import os
os.environ['OMP_NUM_THREADS'] = '1'
os.environ['OPENBLAS_NUM_THREADS'] = '1'
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from panel import Panel, features

ROOT = Path(__file__).resolve().parents[1]
TEST = pd.Timestamp('2026-09-03')
COLUMNS = ['date','store_id','sku_id','rank','confidence','reason','predicted_type']


def train(x, y):
    X, Y = np.concatenate(x), np.concatenate(y)
    model = HistGradientBoostingClassifier(max_iter=85, max_leaf_nodes=13,
                min_samples_leaf=65, l2_regularization=3, learning_rate=.09,
                early_stopping=False, random_state=30)
    model.fit(X, Y > 0)
    subtype = HistGradientBoostingClassifier(max_iter=50, max_leaf_nodes=8,
                min_samples_leaf=45, l2_regularization=3, early_stopping=False,
                random_state=30).fit(X[Y > 0], Y[Y > 0])
    return model, subtype


def generate(folder, dev):
    p = Panel(folder)
    truth = pd.read_csv(folder/'dev_truth.csv', parse_dates=['date'])
    lookup = pd.MultiIndex.from_frame(p.keys)
    truth['idx'] = lookup.get_indexer(pd.MultiIndex.from_frame(truth[['store_id','sku_id']]))
    assert (truth.idx >= 0).all() and p.dev[truth.idx].all() and truth.date.max() < TEST
    labels = {d:g for d,g in truth.groupby('date')}
    xs, ys, rows, excluded = [], [], [], []
    model = None
    for day, keep, x, prior, decoy in features(p):
        if day == TEST or (dev and day.strftime('%m-%d') in ('06-11','07-01','08-01')):
            model, subtype = train(xs, ys)
        if dev or day >= TEST:
            scores = np.full(len(x), -1.)
            if model is None:
                scores[keep] = 1/(1+np.exp(np.clip(6-prior[keep], -30, 30)))
            else:
                scores[keep] = model.predict_proba(x[keep])[:,1]
            chosen = []
            for ids in p.groups:
                valid = ids[scores[ids] >= 0]
                chosen.extend(valid[np.argsort(-scores[valid], kind='stable')[:20]])
            types = (subtype.predict(x[chosen]) if model is not None else
                     np.where(x[chosen,4] > .92, 2, 1))
            ranks = {}
            for j, kind in zip(chosen, types):
                store, sku = p.keys.iloc[j]
                ranks[store] = ranks.get(store, 0)+1
                gap, stock, prob = x[j,[1,5,6]]
                note = 'last known' if x[j,16] else 'recorded'
                unit = 'day' if gap == 1 else 'days'
                noun = 'unit' if stock == 1 else 'units'
                reason = (f'No sales for {int(gap)} open {unit} with stock. '
                          f'{int(stock)} {noun} {note}. Sells on {prob:.0%} of available days.')
                rows.append((day,store,sku,ranks[store],round(float(scores[j]),6),
                             reason,'phantom' if kind == 1 else 'misplaced'))
            if dev:
                for j in np.flatnonzero(decoy & (x[:,5] > 0)):
                    excluded.append((day,*p.keys.iloc[j],int(x[j,17]),'delisted'))
        # Attach the public target only after that morning's predictions.
        if day < TEST:
            y = np.zeros(len(x), np.int8)
            if day in labels:
                g = labels[day]
                y[g.idx] = g.label_type.map({'phantom':1,'misplaced':2,'delisted':0})
            ids = keep[p.dev[keep]]
            xs.append(x[ids])
            ys.append(y[ids])
    return pd.DataFrame(rows, columns=COLUMNS), excluded


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=Path, default=ROOT/'data')
    parser.add_argument('--out', type=Path, default=ROOT/'submission'/'R1_predictions.csv')
    parser.add_argument('--dev', action='store_true')
    args = parser.parse_args()
    result, excluded = generate(args.data, args.dev)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    test = result[result.date >= TEST]
    test.to_csv(args.out, index=False, lineterminator='\n')
    print(len(test), 'test picks written to', args.out)
    if args.dev:
        from report import report
        report(args.data, result[result.date < TEST], excluded, ROOT/'FULL_CODE'/'reports')
