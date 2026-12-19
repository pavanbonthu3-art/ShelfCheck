"""Validate the file and rerun on a physically shortened copy."""
from pathlib import Path
import argparse
import tempfile
import subprocess
import sys
import shutil
import pandas as pd
import pyarrow.parquet as pq

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--data', type=Path, default=root/'data')
parser.add_argument('--cut', default='2026-09-13')
args = parser.parse_args()
source = root/'submission'/'R1_predictions.csv'
f = pd.read_csv(source)
keys = ['date','store_id']
assert set(f.date) == set(pd.date_range('2026-09-03','2026-09-30').strftime('%Y-%m-%d'))
assert set(f.store_id) == set(pd.read_csv(args.data/'store_master.csv').store_id)
assert len(f) == 14000 and not f.duplicated(keys+['sku_id']).any()
assert f.groupby(keys).size().eq(20).all() and (f.groupby(keys).cumcount()+1).equals(f['rank'])
assert f.confidence.between(0,1).all() and f.groupby(keys).confidence.diff().dropna().le(0).all()
assert f.reason.str.len().gt(0).all() and not f.reason.str.contains(r'[\r\n]').any()
assert f.predicted_type.isin(['phantom','misplaced','delisted']).all()
cut = pd.Timestamp(args.cut)
assert pd.Timestamp('2026-09-02') <= cut < pd.Timestamp('2026-09-30')
with tempfile.TemporaryDirectory() as tmp:
    dest = Path(tmp)
    for name in ['store_master.csv','sku_master.csv','dev_truth.csv']:
        shutil.copyfile(args.data/name, dest/name)
    name = 'daily_sales_inventory.parquet'
    table = pq.read_table(args.data/name, filters=[('date','<=',cut)])
    pq.write_table(table, dest/name)
    del table
    out = dest/'asof.csv'
    subprocess.run([sys.executable,str(Path(__file__).with_name('run.py')),
                    '--data',tmp,'--out',str(out)],check=True)
    expected = source.read_bytes().splitlines(keepends=True)[:1+500*(cut-pd.Timestamp('2026-09-01')).days]
    assert b''.join(expected) == out.read_bytes()
    print('Format OK. Identical prefix:',len(expected)-1,'rows.')
