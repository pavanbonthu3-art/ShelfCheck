"""Daily panel. Each row of each matrix represents one complete business date."""
import pandas as pd
import numpy as np


class Panel:
    def __init__(self, folder):
        df = pd.read_parquet(folder / 'daily_sales_inventory.parquet')
        self.days = pd.date_range(df.date.min(), df.date.max())
        n = len(df) // len(self.days)
        self.keys = df.iloc[:n][['store_id', 'sku_id']].astype(str).reset_index(drop=True)
        if self.keys.duplicated().any() or not np.array_equal(
                df.date.values, np.repeat(self.days.values, n)):
            raise ValueError('Expected the complete date-sorted panel')
        for col in self.keys:
            codes = pd.factorize(df[col])[0].reshape(-1, n)
            if not (codes == codes[0]).all():
                raise ValueError('Store/SKU order changed')
        self.sales = df.units_sold.to_numpy().reshape(-1, n)
        self.promo = df.on_promo.to_numpy().reshape(-1, n)
        raw = df.on_hand_eod.to_numpy(dtype=np.float32, na_value=np.nan).reshape(-1, n)
        self.missing = np.isnan(raw)
        self.stock = pd.DataFrame(raw).ffill().fillna(0).values
        self.catalog = pd.read_csv(folder/'sku_master.csv').set_index('sku_id')
        self.stores = pd.read_csv(folder/'store_master.csv').set_index('store_id')
        self.store, self.names = pd.factorize(self.keys.store_id)
        self.sku, _ = pd.factorize(self.keys.sku_id)
        self.groups = [np.flatnonzero(self.store == i) for i in range(len(self.names))]
        self.dev = self.stores.loc[self.keys.store_id, 'label_split'].eq('dev_labelled').values


def features(p):
    """Yield morning features before incorporating that date's data."""
    n = len(p.keys)
    products = p.catalog.loc[p.keys.sku_id]
    packs = products.case_pack.values
    categories = pd.get_dummies(products.category, dtype=int).to_numpy()
    index = np.arange(n)
    last = np.full(n, -1)
    flat = np.zeros(n, int)
    quiet = np.zeros(n, int)
    surprise = np.zeros(n)
    chain_gap = np.zeros(p.sku.max()+1, int)
    opened, active, sold, volume, inventory, promos = np.zeros((6, n))
    recent_sales = np.zeros(n)
    recent_open = np.zeros(n)
    last_inflow = np.zeros(n)
    store_open = []
    # Replenishment history and discrepancies observed at previous counts.
    adjustments, deliveries, low_sum, low_sq, exact, risk = np.zeros((6,n))
    last_delivery = np.zeros(n)
    previous_low = np.zeros(n)
    run_promo = np.zeros(n)
    last_zero = np.zeros(n)
    last_reduction = np.zeros(n)
    recent_zeros = np.zeros(n)
    sku_count = np.bincount(p.sku)[p.sku]
    for i, day in enumerate(p.days):
        s, h = p.sales[i], p.stock[i]
        prev = p.stock[max(0, i-1)]
        trading = np.bincount(p.store, weights=s)[p.store] > 0
        store_open.append(trading)
        available = trading & ((prev > 0) | (s > 0))
        # Bernoulli sale-day probability is less sensitive to bulk purchases.
        prob = (sold + 1) / (active + 2)
        evidence = -np.log1p(-prob) * (1 + .38*p.promo[i])
        surprise = np.where((s > 0) | (h <= 0), 0,
                            surprise + evidence * trading * (prev > 0))
        quiet = np.where((s > 0) | (h <= 0), 0, quiet + trading * (prev > 0))
        flat = np.where((prev == h) & (s == 0), flat + trading, 0)
        last = np.where(s > 0, i, last)
        last_inflow = np.where(h+s > prev, i, last_inflow)
        chain_gap = np.where(np.bincount(p.sku, weights=s) > 0, 0, chain_gap + 1)
        delta = h + s - prev
        reliable = ~p.missing[i] & ~p.missing[max(i-1,0)] & (i > 0)
        receipt = reliable & (delta >= packs) & (delta % packs == 0)
        reduction = reliable & (delta < 0)
        last_reduction = np.where(reduction, i, last_reduction)
        last_zero = np.where(h == 0, i, last_zero)
        last_delivery = np.where(receipt, delta, last_delivery)
        previous_low = np.where(receipt, prev, previous_low)
        deliveries += receipt
        low_sum += prev * receipt
        low_sq += prev**2 * receipt
        adjustments += reduction
        risk += reduction & (day.day <= 4)
        exact += (h % packs == 0) & (s > 0)
        run_promo = np.where(quiet > 0, run_promo+p.promo[i],0)
        recent_zeros += (h == 0)
        if i >= 28:
            recent_zeros -= p.stock[i-28] == 0
        active += available
        opened += trading
        sold += s > 0
        volume += s
        inventory += h
        promos += p.promo[i]
        recent_sales += s
        recent_open += trading
        if i >= 56:
            recent_sales -= p.sales[i-56]
            recent_open -= store_open[i-56]
        tomorrow = day + pd.Timedelta(days=1)
        if tomorrow < pd.Timestamp('2026-06-04'):
            continue
        if tomorrow > pd.Timestamp('2026-09-30'):
            break
        rate = volume / np.maximum(active, 1)
        mean_stock = inventory / (i+1)
        relative = h / np.maximum(mean_stock, 1)
        chain = chain_gap[p.sku]
        chain_rate = np.bincount(p.sku, weights=prob)[p.sku]
        decoy = (chain >= 2) & (chain * chain_rate > 10)
        # First month without past public labels uses this transparent prior.
        prior = surprise - .85*np.log(relative+.1) - .35*np.log1p(quiet)
        prior -= 2*(flat < quiet) + 2*(h > 3*mean_stock)
        keep = np.flatnonzero((h > 0) & (quiet > 0) & ~decoy)
        a = np.maximum(last, 0)
        low = low_sum / np.maximum(deliveries,1)
        spread = np.sqrt(np.maximum(0,low_sq / np.maximum(deliveries,1)-low**2))
        peer = lambda v: (np.bincount(p.sku,weights=v)[p.sku]-v)/np.maximum(1,sku_count-1)
        # Compare remaining units against the store's own past delivery points.
        x = np.column_stack([
            surprise, quiet, flat, i-last, relative, h, prob, rate,
            recent_sales / np.maximum(recent_open, 1), h/packs,
            h/np.maximum(rate, .01), i-last_inflow, p.sales[a, index],
            p.stock[a, index]/np.maximum(mean_stock, 1),
            (last_inflow >= last), (flat < quiet), p.missing[i],
            chain, chain_rate, promos/(i+1), np.full(n, tomorrow.day),
            (i-last >= tomorrow.day), products.unit_price_inr, categories,
            (h-low)/(spread+1), h-low, h%packs, h%packs==0, packs,
            h-last_delivery, h/np.maximum(last_delivery,1),
            previous_low, i-last_zero, i-last_reduction, recent_zeros,
            low, spread, adjustments, risk, peer(risk), peer(adjustments),
            peer(quiet>0), peer(surprise>4), run_promo,
            p.sales[a,index]/np.maximum(rate,.1), h+p.sales[a,index],
            exact/np.maximum(sold,1), p.stock[a,index]%packs,
            last_inflow-last, (i-last_inflow)*rate/np.maximum(mean_stock,1)
        ]).astype('float32')
        yield tomorrow, keep, x, prior, decoy
