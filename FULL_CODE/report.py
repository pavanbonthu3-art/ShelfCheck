"""Retrospective evaluation and a scenario for gross margin recovered."""
import subprocess
import sys
import pandas as pd
from panel import Panel


def report(folder, picks, excluded, out):
    out.mkdir(exist_ok=True)
    csv = out/'dev.csv'
    picks.to_csv(csv, index=False)
    pd.DataFrame(excluded, columns=['date','store_id','sku_id','chain_gap','predicted_type']).to_csv(
        out/'catalog_review.csv', index=False)
    subprocess.run([sys.executable, str(out.parent/'evaluate.py'), '--submission', str(csv),
                    '--truth', str(folder/'dev_truth.csv'), '--out', str(out/'score.json')], check=True)
    truth = pd.read_csv(folder/'dev_truth.csv', parse_dates=['date'])
    truth = truth[truth.label_type.isin(['phantom','misplaced'])]
    keys = ['date','store_id','sku_id']
    hits = picks.merge(truth, on=keys)
    daily = hits.groupby(keys[:2]).size().reindex(pd.MultiIndex.from_product(
        [sorted(picks.date.unique()), sorted(truth.store_id.unique())], names=keys[:2]), fill_value=0)
    (daily/20).rename('precision_at_20').to_csv(out/'daily.csv')
    p = Panel(folder)
    rates = p.keys.copy()
    rates['daily_units'] = p.sales[p.days < '2026-06-04'].mean(axis=0)
    first = hits.groupby('episode_id').date.min().rename('first_hit')
    future = truth.join(first, on='episode_id').query('date > first_hit')
    future = future.merge(rates).join(p.catalog.unit_margin_inr, on='sku_id')
    future['potential_inr'] = future.daily_units * future.unit_margin_inr
    future.to_csv(out/'recovery.csv', index=False)
    gross = future.potential_inr.sum()
    print('Subsequent positive days', len(future), 'gross margin opportunity', gross,
          'annual scenario', gross*.5*365/91*25/13)
    later = picks.copy()
    later.date += pd.Timedelta(days=1)
    print('Repeat share', len(picks.merge(later,on=keys))/len(picks[picks.date>picks.date.min()]))
