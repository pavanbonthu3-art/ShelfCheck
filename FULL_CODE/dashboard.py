"""Build an offline manager view with only history through each alert's eve."""
import json
from pathlib import Path
import argparse
import pandas as pd
from panel import Panel

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--data', type=Path, default=root/'data')
parser.add_argument('--csv', type=Path, default=root/'submission'/'R1_predictions.csv')
parser.add_argument('--out', type=Path, default=root/'FULL_CODE'/'reports'/'ShelfCheck.html')
args = parser.parse_args()
p = Panel(args.data)
rows = pd.read_csv(args.csv)
lookup = {key:j for j,key in enumerate(p.keys.itertuples(index=False, name=None))}
lists = {}
# Only use transactions preceding the worklist. Seven-day peer activity
# provides context for a local gap. It is not a feature attribution.
import numpy as np
peer = {}
for date in rows.date.unique():
    end = (pd.Timestamp(date)-p.days[0]).days
    selling = (p.sales[end-7:end].sum(axis=0)>0).astype(int)
    peer[date] = np.bincount(p.sku,weights=selling)[p.sku] - selling
counts = np.bincount(p.sku)[p.sku]-1
for row in rows.itertuples(index=False):
    j = lookup[row.store_id, row.sku_id]
    end = (pd.Timestamp(row.date)-p.days[0]).days
    assert 28 <= end <= len(p.days)
    period = slice(end-28,end)
    # A fixed pre-dev reference avoids counting the current gap as normal.
    history = (pd.Timestamp('2026-06-04')-p.days[0]).days
    units = float(p.sales[:min(history,end),j].mean())
    lists.setdefault(row.store_id, {}).setdefault(row.date, []).append([
        row.sku_id, p.catalog.at[row.sku_id,'sku_name'], row.confidence,
        row.predicted_type, row.reason, p.sales[period,j].tolist(),
        p.stock[period,j].astype(int).tolist(), p.missing[period,j].tolist(),
        int(peer[row.date][j]), int(counts[j]), round(units,2),
        float(p.catalog.at[row.sku_id,'unit_margin_inr']),
        p.catalog.at[row.sku_id,'category']])
payload = json.dumps([lists,p.stores.store_name.to_dict()],separators=(',',':')).replace('<',r'\u003c')
template = Path(__file__).with_name('view.html').read_text(encoding='utf8')
args.out.parent.mkdir(exist_ok=True, parents=True)
args.out.write_text(template.replace('/*PAYLOAD*/',payload),encoding='utf8')
print(args.out)

# A separate seed for operational stock. This never enters competition features.
snapshot = {'date':str(p.days[-1].date()),'stores':p.stores.store_name.to_dict(),'items':[]}
for (store,sku), j in lookup.items():
    good = np.flatnonzero(~p.missing[:,j])
    if not len(good):
        raise ValueError(f'No stock observation for {store}/{sku}')
    snapshot['items'].append([store,sku,p.catalog.at[sku,'sku_name'],
                              p.catalog.at[sku,'category'],int(p.stock[-1,j]),
                              str(p.days[good[-1]].date())])
args.out.with_name('inventory.json').write_text(json.dumps(snapshot,ensure_ascii=False),encoding='utf8')
