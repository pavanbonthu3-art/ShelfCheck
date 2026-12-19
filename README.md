# ShelfCheck 4 | ZE26R30 · RT-01 · R1

Saffron Retail managers can count products, edit operational stock and review earlier adjustments. The competition worklist remains a reproducible historical simulation. Confirmed receipts and paid transactions update operational stock.

## Windows demo

1. Extract the full ShelfCheck 4 demo ZIP to a new writable folder. Keep the previous project separate. Double-click FULL_CODE/Start.cmd. The demo includes the two generated synthetic views, so it needs only installed Python 3.12 or later. With a clean submission ZIP, follow the reproduction setup below and run dashboard.py first.
2. Leave the terminal running. Visit http://127.0.0.1:8767 if the browser does not open. Create the first local Admin using a unique password of 8–128 characters. Keep it safe. There is no password recovery. No accounts are shipped.
3. Choose a store and search by product, SKU or category. Select Edit, enter the new total quantity, choose a reason and save. Confirm changes of 20 units or more or at least half of positive starting stock. Empty, fractional, negative and unchanged counts are rejected.
4. History shows the selected product. Change history and Clear shows the whole store. Filter by inclusive IST dates. CSV and Print / PDF include every filtered row. Undo creates a reversing entry for the latest change. No earlier entries are removed.
5. Open Morning checks, select a date and product, then View current stock & edit. The historical alert and its 28-day chart remain frozen. The live page shows the latest operational count, even when you start from an older alert. Checking a shelf alone does not change stock.
6. Sign out, then press Ctrl+C in the server terminal to stop. Reopen the same extracted folder to retain records.

## Scan station

Open **Scan & sell** from Inventory. The station uses the same SQLite database as the inventory screen. Select a store and mode before adding items. The browser accepts a barcode from a USB keyboard scanner with Enter, manual entry, a still image or a camera exposed to the browser. The browser camera stops after the first readable barcode. Use Start camera again for the next packet. Check the displayed product before confirming. A scanner should have its input focused. Demo labels can also be printed.

Try STR-06EU, Checkout, Demo labels, the first product, then Complete sale. Alternatively enter 2931805429520. The included synthetic snapshot starts with 24 Aarti Aangan Cotton Wicks packs. One checkout brings this to 23. Try a repeated receipt with the same ID and items. It will be ignored. Use Receive goods and quantity 5 to reach 28. Use Drone / shelf scan to see the product without changing its quantity. Refresh other open tabs to see these changes.

The pack contains no real product barcodes. The generated EAN-13 codes are local demonstration identifiers only. To use a physical package, an Admin scans its unknown code, verifies the product and links it to an existing SKU. This adds a permanent alias across all stores carrying it. Use demo products for testing. Only existing store products are eligible. A single barcode normally identifies a product type. A visible code cannot establish the count behind it, prove an item is missing, or confirm payment.

### Automate from local device exports

Keep the server running. Use one terminal per device, from the extracted project root. The optional bridge logs in with a local Manager or Admin account and watches its own folder every two seconds. Use dedicated trusted folders outside the code tree. Existing matching files are processed at startup. Write complete files via a temporary name followed by a rename. The bridge never deletes files. Supply unique stable receipt IDs. Do not process one sale through both the hand-operated checkout and an automatic feed under different IDs.

```powershell
py -3.12 FULL_CODE/bridge.py pos STR-06EU "$HOME\ShelfDevices\paid"
py -3.12 FULL_CODE/bridge.py delivery STR-06EU "$HOME\ShelfDevices\received"
```

Configure the billing software to export one UTF-8 JSON file per fully paid transaction. A real payment provider is not bundled. The status is trusted, not verified against a bank. A receipt with multiple items commits as one SQLite transaction. For example:

```json
{"store":"STR-06EU","status":"paid","ref":"BILL-1001","lines":{"2931805429520":1}}
```

For a confirmed delivery use the delivery folder and this format:

```json
{"store":"STR-06EU","status":"received","ref":"DEL-1001","lines":{"2931805429520":5}}
```

For an image-exporting camera, install the optional decoder into the same Python environment and run:

```powershell
py -3.12 -m pip install Pillow zxing-cpp
py -3.12 FULL_CODE/bridge.py drone STR-06EU "$HOME\ShelfDevices\photos"
```

The drone or controller must transfer clear JPG or PNG frames into that folder. There is no flight control or vendor integration. Each image produces a sighting per distinct recognised product. Identical photo bytes share a scan ID. A frame with unlinked codes is rejected, so crop to a single readable barcode or link products first. The event list displays the 30 latest records. Stock history contains changes only. Keep images local and avoid including people. Browser decoding uses the bundled @zxing/library 0.21.3, Apache 2.0, see FULL_CODE/ZXING_LICENSE.txt.

Use --once for a single pass. Watch terminal errors, correct the input and re-save it or restart to retry. Sessions expire after eight hours or a server restart. Stop with Ctrl+C. Duplicate reference IDs for the same store and operation cannot deduct or add stock twice. A conflicting reuse is rejected. Failed or unpaid transactions, unsupported codes and insufficient stock must be reconciled before retry. Undo is an inventory correction, not a payment refund. No real billing terminal or aircraft was tested.

Run the local tests from FULL_CODE with `python -m unittest test_inventory test_scans`.

### Storage, accounts and limits

The SQLite file is FULL_CODE/reports/checks.sqlite3. Stop the server before backing this file up. Keep it private and out of submissions. The demo starts with the latest recorded on-hand quantity for each of 14,544 store–SKU pairs through 30 September 2026. Missing readings use the latest earlier observation and show its actual date. This is a synthetic starting point. Automatic feeds require the optional folder bridge. New seeds fill missing rows only. Existing edits survive restarts and regenerating the dashboard. Use a separate clean folder to start a fresh demo.

Admin can edit stock and add Manager or Reviewer accounts. Managers edit all stores, reviewers have read-only access and can export reports. Accounts are local, with salted password hashes and eight-hour sessions that expire on restart. This is a single-machine prototype. Do not expose it to a network. Anyone with operating-system access to the database can copy or modify it. Keep separate browser profiles for separate users.

The server writes a version-checked quantity and an append-only adjustment in one transaction. Each event stores previous and new values, the account, reason, remarks and IST timestamp. Other tabs must refresh. Stale saves are rejected. Reversals preserve the original event. The inventory summary updates after saving. It does not feed stock changes into the benchmark model.

Version 3 is left untouched. To reuse its SQLite physical check records, stop both servers and copy the old checks.sqlite3 to the new reports folder **before the first v4 launch only**. Never replace an existing active database. Browser-only history is separate.

## Reproduction setup

Use 64-bit Python 3.12 (tested on 3.12.16), a CPU and several GB of available RAM. Run commands from the extracted project root. No API key, server, GPU or model download is needed. Dependencies require internet for initial installation. Windows Command Prompt:

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r FULL_CODE/requirements.txt
```

On macOS/Linux use `python3.12 -m venv .venv` then `source .venv/bin/activate` and the same pip command. Create a folder named `data` beside this README. Copy these original pack files into it, keeping their names:

- daily_sales_inventory.parquet
- store_master.csv
- sku_master.csv
- dev_truth.csv

Use the full panel, not the two-store sample. The promotion indicator already incorporates the promotion calendar. No other calendar, episode file, sample submission or external data is required. The data, generated reports and fitted models are excluded from Git.

### Reproduce the submission in one command

```sh
python FULL_CODE/run.py
```

Writes submission/R1_predictions.csv. The committed file covers 25 stores × 28 mornings × 20 ranks = 14,000 rows. Only the 12 hidden stores are scored by the organisers. A different input directory can be supplied with `--data PATH`. Use `--out PATH` to keep a separate result for a shortened panel.

### Build the two demo views

```sh
python FULL_CODE/dashboard.py
```

This builds inventory.json and ShelfCheck.html inside FULL_CODE/reports. The server below provides the full product. For a standalone worklist only, double-click FULL_CODE/reports/ShelfCheck.html in Chrome or Edge. Select a store and date, then any rank. Hover over a day to see unit sales and end-of-day inventory. Both use the same scale. A carried-forward stock reading is marked. Outcomes are saved in browser storage when available. Moving or renaming the file, private browsing or clearing storage may remove access. The demo uses a local HTML file containing synthetic chart extracts. Keep it out of the submission archive.

### Local database and exports

After generating the dashboard, run `python FULL_CODE/server.py` and open http://127.0.0.1:8767. This single-machine demo saves outcomes and a timestamped event history in FULL_CODE/reports/checks.sqlite3. Keep the server on loopback. The offline file and server use separate storage. Refresh to see edits from another tab. Codes 0–4 mean pending, missing, found elsewhere, on shelf and delisted, respectively. Use Next pending, compare all stores for the same date, export an Excel-readable CSV or choose Print / PDF and Save as PDF. The worklist export contains physical results and is separate from the official submission.

The 80% threshold is a visual aid. Repeat alerts compare consecutive published lists. Peer evidence counts other stores selling the product over the previous seven days. Daily margin at risk sums pre-dev daily units (rounded to two decimals) × unit margin for all picks, assuming every alert is real. It is a scenario, independent of the annual calculation below.

For a jury walkthrough, select September 3, STR-06EU, rank 1. Compare the 28-day plot with the longer gap in the reason. Next show a lower-ranked item and explain why a slow seller has weaker evidence. Switch stores to show the 20-check limit.

## Validation

```sh
python FULL_CODE/run.py --dev
python FULL_CODE/holdout.py
python FULL_CODE/test_inventory.py
python FULL_CODE/check.py --cut 2026-09-19
```

The first command also regenerates the final submission. It invokes the supplied evaluate.py unchanged. FULL_CODE/reports contains dev.csv, score.json, daily.csv (precision for each public store-day), catalog_review.csv (possible delistings outside the worklist) and recovery.csv (impact arithmetic). To score again:

```sh
python FULL_CODE/evaluate.py --submission FULL_CODE/reports/dev.csv --truth data/dev_truth.csv --out FULL_CODE/reports/score.json
```

| Public dev metric | Pack baseline | ShelfCheck |
|---|---:|---:|
| Precision at 20 | 39.65% | 54.47% |
| Positive row recall | 40.51% | 55.66% |
| Positive episode recall | 19.91% | 32.15% |
| Checks spent on delisted items | 5.20% | 0.02% |

Both methods were scored on 1,183 store-days, June 4 through September 2. ShelfCheck hit 12,888 of 23,156 positive shelf-days, averaging 10.89 hits per 20 checks. The public ceiling was 86.56%. Public data informed the design, so these figures are development estimates. No hidden labels were available.

Separate transfer check: the first public store per format in master order (STR-06EU, STR-BFPW, STR-H5GD) supplied no training labels. Training on the other ten through August 5 and evaluating August 6 through September 2 gave 979 hits in 1,680 checks (58.27%). This small public simulation does not predict the hidden leaderboard score.

The format check validates coverage, ranks, confidence order, types, reasons and duplicates. It physically cuts a temporary Parquet copy after the requested day, runs the predictor in a new process and compares the entire CSV prefix byte for byte. A cut on September 19 should reproduce September 3–20 inclusive. The code expects the original sorted, complete daily panel with dates removed only at the end. Before September 2 there are no eligible test mornings, so only the header is written.

## How the detector works

1. **Read history.** panel.py aligns each store and SKU across dates. Missing stock is carried forward within each series, with zero used before any reading. A store with zero sales across its range is treated as closed. That day adds no evidence of missed sales.
2. **Measure an unusual gap.** Estimate sale-day probability as (sale days + 1) / (available days + 2). An available day has opening stock or a sale. On an open day with stock and no sales, accumulate −log(1 − prior sale probability), weighted 1.38 on promo days. The weight is a heuristic. Reset on sales or depleted stock. One missed open day can qualify because a fast seller may rarely miss even one. A slow seller accumulates evidence gradually. This is a ranking feature, not a calibrated statistical test.
3. **Filter possible delistings.** If every store carrying a SKU has stopped selling it for at least two calendar days and the gap times the sum of historical sale probabilities exceeds 10, route it to catalogue review. This avoids spending checks on chain-wide stops. Regional delistings may escape the filter and synchronised closures may trigger it incorrectly.
4. **Rank.** run.py uses histogram gradient boosting with binary log loss. Features include surprise, unchanged stock days, relative stock, case pack, recent and historical demand, prior deliveries inferred from inventory increases, month timing, category and price. The updated features compare remaining units against prior receipt points, use case-pack multiples to infer replenishments and measure stock reductions unexplained by sales across similar shelves. A correction is a signal, never proof of loss. Neither store nor SKU ID is a predictor. Rank within each store by descending model output with stable input order for ties. Confidence is a model score between zero and one, with no separate calibration. Some stores have very few credible candidates. Lower ranks can be weak because the metric always divides by 20.
5. **Explain and verify.** A second classifier trained on positives estimates phantom versus misplaced. Low residual stock and normal-sized stock after a delivery can suggest different causes. These are hypotheses. On labelled flagged rows type accuracy was 82.38%, including 91.21% for phantom and only 44.20% for misplaced. Suspected delistings are screened separately. Always check shelf location, back room, promotional displays and catalogue status before correcting a count.

### Time boundary and transfer

The morning of d is scored after processing d−1. Panel shape is validated on load. All demand statistics, peer activity and inventory inputs advance one day at a time. The first seven dev mornings use a rule based on surprise and relative inventory with penalties for stock changes and unusually high stock. Its sigmoid score is heuristic. Dev models refit June 11, July 1 and August 1 using earlier public labels only. September 3 fits once on all eligible public examples through September 2. Model parameters then stay fixed while observed features advance. No hidden-store labels or future recoveries enter training. Public truth is joined only for the training period. The official evaluator ignores predictions outside the truth scope.

### Daily operations and limitations

Across all 25 stores, 78.67% of picks after the first dev morning also appeared the previous day. The benchmark leaves unresolved shelves in place, so repeated high-risk items remain eligible. For live use, persist outcomes, suppress verified cases until new evidence arrives, and backfill from the next unverified ranks. Saved outcomes do not suppress future alerts. Audit false alarms by format and slow-seller group, and route severe feed failures to a data steward. Single-day stock errors and unusual festival demand can still cause false positives. The model has no explicit regional holiday adjustment. A newly empty shelf with no prior warning is often impossible to catch on its first morning.

## Annual gross margin scenario

For each positive dev episode caught at least once, count only labelled days strictly after its first hit, within the public window. This leaves 12,216 opportunity days. For each, multiply the store-SKU mean units per calendar day before June 4 by the catalogue unit margin. Sum once per episode-day. No same-day credit or repeated recovery for repeat alerts.

- Observed-window potential for 13 stores = ₹386,148.83.
- Assume 50% is recovered after verification and replenishment.
- ₹386,148.83 × 0.50 × 365 / 91 × 25 / 13 ≈ **₹14,89,268 per year** across 25 stores.
- At 25% and 75% recovery, approximately ₹7.45 lakh and ₹22.34 lakh.

This scenario assumes similar store mix and seasonality. It excludes labour, substitution, promo margin changes and implementation costs. It is not measured savings or net profit. Validate with matched stores and actual post-check sales before budgeting.

## Packaging and provenance

Team ZE26R30. Synthetic TalentAP R1 data and official evaluator supplied by the organisers. The detector, demo, checks and documentation were developed with OpenAI Codex assistance. No real staff or customer data is used. All code lives under FULL_CODE. From a clean clone with the predictions committed, run `git archive --format=zip --output=../ZE26R30_R1.zip HEAD`. Review any separate participant rules and on-site challenge changes before submission.
