# Milestone 6 — Economics and shared currency display

Completed 2026-10-26 locally. No hosted deployment, ESP32, physical commands or
new EMS algorithm. Protected engines/S0–S3 outputs, scenario revisions/results
and PVGIS sources are retained. No new dependency was required.

## Delivered behavior

- Dedicated **Economics** page (`/#economics`) for protected S0–S3 and current
  calculated custom scenarios. Cards identify selection, revision/snapshot,
  full source year, source status, economics mode and battery boundary. Empty
  and stale custom selections show explicit states instead of old current totals.
- Full-month and annual building energy/demand/service/Ft/VAT charges, rooftop
  and total export credit, building bill, attributed plant gross/tax/net sales,
  independent separate-meter revenue, plant costs and combined energy expenditure.
  Behind-meter attribution is informational; it is never deducted twice.
- Equipment O&M and total operating expenditure are shown separately from the
  plant-inclusive energy ledger. Year-zero capital investment is separate from
  operation. Missing financial prerequisites remain unavailable; absent/disabled
  plants retain their explicit not-applicable/unbuilt cost basis.
- Saved NPV/IRR/payback values and statuses, full cash-flow chart/table and
  valuation years. No change to compatibility year-25 omission or corrected
  horizon/battery rules. The card labels its native S0 financial reference.
  Selecting another baseline changes the operating comparison only; it cannot
  silently redefine a saved lifecycle metric.
- Comparison guard flags different modes, boundary policies/unsettled annual
  battery changes, source/period, tariff, finance or native reference bills,
  and missing operating totals. Protected S0/S2 is explicitly flagged because
  compatibility retains unmatched battery energy. Corrected custom comparisons
  with identical assumptions and zero net annual stored-energy change can pass.
- A shared top THB/EGP/USD selector formats result money and chart axes in
  Economics, Overview and scenario summaries. It keeps one pinned snapshot
  across cards/currency switches/navigation. Native input editors/raw provenance
  remain clearly THB. Reload starts in THB. No tariff, energy, dispatch, IRR,
  payback, saved financial value or production source is changed by display.

## FX contract and actual network request

Official [v2 documentation](https://frankfurter.dev/) and
[currency coverage](https://api.frankfurter.dev/v2/currencies) were checked before
selection. Use Frankfurter's public blended USD-base feed, not individual-provider
routes. Source attribution is visible. Exact validation/cache/conversion rules
and provider links are in `calculation-methodology.md`.

One **real** Python request succeeded on 2026-10-26, recorded at
`2026-10-26T14:49:19.236444+00:00` during that retrieval session:

```text
GET https://api.frankfurter.dev/v2/rates
    ?base=USD&quotes=THB,EGP&expand=providers
Blended as-of date: 2026-10-26 (date precision, no intraday provider timestamp)
USD base: USD=1, THB=33.752, EGP=55.462
Derived THB→EGP = 1.6432211424508176
Derived THB→USD = 1 / 33.752
Response SHA-256:
77cc36e0ada13122f5c3a8cc5e5176d51e74b0eb72fee0f3e5f87f270592f420
Snapshot:
fx-34208b5606138a6eeb2a74daa4673a2e551f7473d4f9008764f4982a011410eb
```

This is an observed API example, not a rate recommendation or a future fixed
test value. The complete raw response, contributing observations and hash are
stored in ignored `data/local/solar-live-qa.sqlite3`; the generated
`data/processed/fx-live-check.json` records provenance. Contributing provider
dates differ and some are older than the blended date; this is not asserted to
be a single central bank's latest transaction quote. The adapter records UTC
retrieval separately from the provider's date precision.

Later browser verification reused this **real cached response**. It did not
mock successful rates. Explicitly labelled UI mocks exercised stale/provider/
backend/no-cache failure cases. A labelled synthetic money fixture also verifies
positive/negative half-cent UI rounding; it does not change stored project results.
Deterministic Python tests use synthetic USD
base THB=40/EGP=50 fixtures, never production fallbacks.

Snapshots/raw responses persist in the existing SQLite file with integrity
hashes. Successful responses refresh at most once per 24 hours; failures back off
at least 20 minutes and honor a longer valid Retry-After. Expired/failed caches
are stale; missing/invalid cache retains THB. Rows require both currencies at
the same blended date, finite positive rates and no future/stale fresh response.
One snapshot is pinned for a displayed comparison, with an explicit refresh.

## Verification actually performed

| Check | Observed result |
| --- | --- |
| Protected reconciliation | PASS: 175,913 comparisons, all 48 monthly scenario bills; max monthly difference 5.82e-10 THB; max annual monetary difference 2.55e-8 THB |
| Python suite | PASS: 57 tests (47 existing + 10 Economics/FX tests); focused Economics/FX tests rerun after Retry-After handling |
| FX arithmetic | Correct direction and USD-derived cross rates; explicit half-up decimal rounding for positive/negative examples; null/missing/zero/NaN/invalid currencies rejected or unavailable |
| Persistent cache/failure | New service/DB connection reuses snapshot; 24-hour policy and persisted failure backoff; 429 Retry-After; timeout/HTTP/malformed/missing/mixed-date/future/old quote failures; corrupt cache rejected; no valid cache returns THB |
| Economics ledgers | Building charges minus credit equal bill; combined ledger and equipment O&M counted once; separate-meter unknown revenue keeps known building bill while affected totals/finance unavailable; behind-meter revenue not deducted twice |
| Identity/comparison | Protected/current custom metadata, native reference, valuation years and undefined metrics; empty/stale results explicit; mode/horizon/battery incompatibility flagged |
| Mutation/persistence | Repeated EGP/USD/THB display leaves complete canonical API results and saved scenario record unchanged; physical and financial engines not edited |
| Frontend build | PASS: TypeScript and Vite production build |
| Economics browser | PASS: 10 recorded checks including real cached quotes, all result money/axes in selected currency, invariant IRR/payback, single snapshot, exact THB return, custom results/reopening references, navigation, missing money, stale/empty/error/offline states |
| Regression browsers | Overview's 10 checks, 4A scenario workflow, 4B both-meter/import workflow and Solar Explorer real-cache workflow all passed |
| Desktop/mobile | Economics controls/ledger/investment/cash flows/missing-input state visually inspected; 1512px desktop and 390px mobile, no horizontal page overflow |
| Dependency/syntax | `pip check` and `compileall` passed; no dependency installed for this milestone |
| Original sources | Workbook and both reference PNG SHA-256 hashes still match `source-audit.md` |

Authoritative baseline tolerances are unchanged (including 0.01 THB money).
Battery boundary compatibility uses 1e-6 kWh; native reference-bill compatibility
uses 0.01 THB. FX cross-rate browser check uses 1e-12 absolute factor tolerance;
result money is rounded only at display to two decimals. Overview now uses that
same two-decimal formatting; browser text assertions were updated, not its
underlying financial values.

Artifacts (generated, ignored): `frontend/test-results/economics-checks.json`,
`economics-desktop.png`, `economics-card.png`, `economics-mobile.png`,
`economics-mobile-viewport.png`, `economics-missing-inputs.png`, existing
regression screenshots/JSON, `data/processed/reconciliation.json` and the real
FX report above. QA uses a separate database; normal user data is not replaced.
Local verification used backend 8015 and preview 4173; QA-owned servers are
stopped afterward.

## Main files, operation and limits

`fx.py` fetches/validates/archives rates and calculates cross rates →
`Currency.tsx` pins one snapshot and formats display units. Separately,
protected model or saved custom result → `economics.py` read-only projections/
comparison guards → `EconomicsView.tsx` ledgers, metric statuses and charts.
`main.tsx` exposes the page and shared selector; `ScenarioView.tsx` reuses the
same formatter. `main.py` wires routes/services without changing engine versions
or rewriting scenarios. `test_economics_fx.py` and `tests/economics.cjs` cover
contracts and the browser. Setup/exact run commands and QA seeding are in README.

No end-user export feature is implemented; canonical API/reconciliation JSON
remains THB. Future converted exports must include original money and the exact
snapshot/factor. Input editors/raw source data are intentionally not converted.
The selected baseline is an operating comparison, not a new capital-investment
IRR calculation. Financial assumptions and approvals remain unverified as before.
FX is current-rate illustration, not historical accounting, an exchange quote,
future forecasting or FX-risk analysis. No holiday/15-minute tariff corrections,
new dispatch strategy, debt/tax/salvage or battery-aging model was introduced.

Next milestone: dedicated load analysis and a separately scoped EMS comparison
with identical equipment, sources, tariffs and cyclic boundary rules. Hardware
integration remains separately authorized work.
