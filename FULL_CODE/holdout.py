"""Simulate rollout to a Hyper, a Market and an Express with no training labels."""
from run import ROOT, Panel, features, train, np, pd
import argparse

parser = argparse.ArgumentParser()
parser.add_argument('--data', type=type(ROOT), default=ROOT/'data')
args = parser.parse_args()
p = Panel(args.data)
held = p.stores.query("label_split == 'dev_labelled'").groupby('format').head(1).index
print('Held stores:',list(held))
mask = p.keys.store_id.isin(held).values
truth = pd.read_csv(args.data/'dev_truth.csv',parse_dates=['date'])
truth = truth[truth.label_type.isin(['phantom','misplaced'])]
truth['idx'] = pd.MultiIndex.from_frame(p.keys).get_indexer(
    pd.MultiIndex.from_frame(truth[['store_id','sku_id']]))
xs, ys, hits = [], [], []
for day, keep, x, _, _ in features(p):
    if day > pd.Timestamp('2026-09-02'):
        break
    target = np.zeros(len(x),dtype=np.int8)
    g = truth[truth.date == day]
    target[g.idx] = g.label_type.map({'phantom':1,'misplaced':2})
    if day < pd.Timestamp('2026-08-06'):
        ids = keep[p.dev[keep] & ~mask[keep]]
        xs.append(x[ids])
        ys.append(target[ids])
        continue
    if day == pd.Timestamp('2026-08-06'):
        model, _ = train(xs, ys)
    for store in held:
        ids = keep[(p.keys.store_id.values[keep] == store)]
        score = model.predict_proba(x[ids])[:,1]
        checks = ids[np.argsort(-score, kind='stable')[:20]]
        hits.append((target[checks]>0).sum())
print('28-day unseen-store precision@20:',sum(hits), '/', 20*len(hits), np.mean(hits)/20)
