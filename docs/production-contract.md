# Production contract — milestone 5

Authoritative validation lives in `backend/app/pv_assets.py` and `pvgis.py`.
The protected workbook importer and original monthly typical-day profiles are
unchanged. Every production record is immutable, content-addressed, source-year
aligned and separate from a scenario's mutable draft or saved revision.

## Common boundary

- One explicit-offset interval-start timestamp per building hour; values are
  **hourly-average kW/kWp**, not instantaneous measurements. Multiply by asset
  kWp and one hour for interval kWh. Reject gaps/duplicates/negative/nonfinite
  values, mismatched design or a different building-source SHA/period.
- Record kind/declaration/reference, coordinates, fixed site UTC offset, tilt,
  clockwise-from-north azimuth, units, loss/clipping stage, year, original source
  hash and retained interval-quality flags. Source offset does not move the
  building clock, historical load or tariff.
- File and hypothetical sources retain the milestone-4 contract in
  `calculation-methodology.md`. Raw CSV remains stored. Synthetic development
  profiles are visibly hypothetical; no fallback from a failed provider call.
- PVGIS source designs also bind capacity, aggregate loss percentage and
  mounting assumption. A change to those source-dependent fields needs matching
  production. Inverter power is an independent local cap and may be recalculated
  without fetching weather again. Saved input edits invalidate scenario results.

## Bundled S4 representative-day reconstruction

`backend/app/presets/S4.json` and `S4-monthly-day.csv` are source-controlled
inputs. The table stores **absolute 550 kWp plant interval kWh**, derived once
from `PV_From_SheetFinal!B17:M40` Wh/kWp × 550/1000 under the user's explicit
old-system profile reuse assumption. The original `PV power PLANT [KWh]` table
was not supplied in this checkout; this is a labelled reconstruction, not a
verified transcription. The supplied annual target matches exactly; independent
plant-image monthly/cell reconciliation remains unavailable.

For each 2019 +07:00 interval start repeat its month's hour, divide interval
kWh by one hour and by **550** for `power_kw_per_kwp`. Do not size the absolute
table again. All 8,760 timestamps pass the existing CSV validator; retain the raw
CSV, source/manifest/table hashes and reconstruction quality flag. No filling,
provider request, forecast or measured-output claim is involved.

Orientation and AC/loss/clipping applicability are unresolved in the original
source. No production record is attached until the user explicitly confirms
or assumes them; status remains `user_confirmed_assumption_not_independently_verified`.
Record source-reported 14% losses, never multiply by 0.86. Before-limit sources
use the existing single local inverter cap; after-limit sources require the
same supplied reference inverter and are not capped twice. Reject source-bound
capacity/loss/design changes; S4's absolute energy input cannot be resized by
an implicit second scaling. Land, export limits and financial prerequisites
continue to use the existing incomplete-input behavior.

See [S4 source audit and UI steps](s4-ground-preset.md).

## PVGIS provider decision and official references

Checked 2026-10-26 against the official [API documentation](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/using-pvgis-5/api-non-interactive-service_en),
[production release page](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/using-pvgis-5_en),
[hourly tool](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/using-pvgis-5/pvgis-5-tools/hourly-radiation_en)
and [user manual, hourly data section](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/using-pvgis-5/pvgis-user-manual_en).
The [v6 reference](https://photovoltaic-geographic-information-system.ec.europa.eu/api/v6/redoc)
also exists; this adapter deliberately pins the documented 5.3 production route
and inspected ERA5 response contract. It does not claim 5.3 is the only API,
silently upgrade versions/datasets, or use satellite samples with this adapter.

Python GET: `https://re.jrc.ec.europa.eu/api/v5_3/seriescalc`.
Explicit `raddatabase=PVGIS-ERA5`, historical coverage 2005–2023, crystalline
silicon (`crystSi`), `pvcalculation=1`, `peakpower` in kWp, fixed tracking,
terrain horizon enabled, no optimal-angle options. UI azimuth north/east/south/
west 0/90/180/270 maps to provider aspect -180/-90/0/90. Tilt is degrees from
horizontal. `free` means free-standing/ventilated; `building` means building
integrated, not an automatic synonym for every rooftop.

## Timestamp conversion and energy

The actual successful ERA5 JSON says `P` is W and timestamps are hourly
averages; rows are UTC `YYYYMMDD:HH30`. The manual distinguishes these averages
from instantaneous satellite irradiance. Only this ERA5 contract is supported.
Interpret each sample as the modeled average for `[timestamp−30m,timestamp+30m)`.
Reject different units, dataset, semantics, ordering, missing records or design
echoes. Irradiance averages and nonlinear PV modeling are still estimates; this
does not reconstruct subhourly generation or validate the underlying model.

Integrate overlap of these bins onto each building-clock one-hour interval:

```text
energy_target_kWh = sum(P_provider_W / 1000 * overlap_seconds / 3600)
power_target_kW_per_kWp = energy_target_kWh / (1 hour * requested_capacity_kWp)
```

Require 3,600 seconds of coverage for **every** target interval. No nearest-hour
shift, interpolation, filling, duplicated endpoints or extrapolation. Fractional
offsets use explicit weighted overlaps, assuming uniform power inside each
provider bin; subhourly timing remains unknown. Retain all contributing `Int`
flags (1 means provider-reconstructed radiation, not measured PV).

Request all UTC calendar years intersecting the target building-clock year.
Bangkok 2019 at UTC+7 needs 2018 **and** 2019: the first target is
2018-12-31 17:00 UTC; the last ends 2019-12-31 17:00 UTC. Retain the full raw
response, count outside-window records explicitly and report selected-window
energy, aligned energy and residual. Do not confuse two requested UTC years'
total with one building year. If boundary years exceed provider coverage, reject
the selection explicitly. The positive-offset first selectable full year is
therefore 2006, although provider coverage starts in 2005.

Explorer can inspect other complete weather years, including leap years, using
the same building clock for both locations. Only the exact workbook year can
be saved for attachment. No year remapping or leap-day deletion is implemented.

## Losses and clipping

`P` is loss-adjusted modeled system output; normalize W→kW→kW/kWp only. Never
multiply by another loss factor or inverter efficiency. Its `ac_before_inverter_limit`
stage specifically means **before this application's configured AC cap**, not
raw DC or proof that all provider implicit clipping is absent. The user's
aggregate system-loss assumption must exclude the additional local cap loss.
Provider implicit losses cannot be disaggregated from the returned series.

Seriescalc does not expose the configured inverter AC rating. Apply
`min(modeled_hourly_average_kw, inverter_kw)` once locally, report that difference
as additional hourly-cap clipping, then dispatch and apply per-meter export
caps. Subhourly peaks, detailed inverter efficiency and true clipping energy
cannot be recovered. Already-clipped file imports instead require identical
capacity/inverter and are never clipped again. Export curtailment is separate.

## Persistence and failures

SQLite `solar_raw` stores canonical fixed-origin provider parameters, complete
original response bytes, URL, retrieval UTC time and response SHA-256; `solar_runs`
stores immutable aligned analyses and design. Identical provider requests share
the cached successful response across restarts. Local inverter/site-label edits
can create a different analysis without another identical provider request.
The same service serializes in-flight requests; there is no background refresh
or automatic retry storm. Historical cache has no automatic expiry; changed
adapter/source/design identities yield distinct analyses and cannot overwrite
old production records.

Saving a compatible analysis adds an immutable `productions` record; attaching
creates a scenario revision containing its production ID and explicit design.
Rooftop capacity changes only through that deliberate attachment or scenario
edit. Ground module count is cleared on a capacity change, never invented.
Ground enablement, land, limits, sale terms and costs are not guessed by fetching.

Custom panel-count sizing does not change this source contract. Python derives
DC kWp from the saved integer count and per-panel rating. A module-mode rooftop
attachment must match that derived capacity; mismatched attachments are rejected
without altering the scenario. Resizing an attached asset makes results stale
and requires matching PVGIS production before calculation. An explicit rooftop
attachment in area mode selects direct-capacity mode, without inventing module
counts. Ground counts cleared after a different-capacity attachment must be
entered again before module-mode calculation. No source records are rewritten,
and included-clipping imports still require exact reference capacity/inverter.

Timeouts return 504, network failures 503, provider coverage/rejection 422,
rate limits/overload (429/529) return 429 with `Retry-After` when supplied,
invalid responses and other provider failures 502. Failed responses are not
cached as production. SQLite/source integrity and optimistic scenario revision
checks remain enforced. Raw responses and analyses survive backend restarts;
back up the whole database with the backend stopped.

## Map and test data

Leaflet uses public OpenStreetMap tiles with visible attribution, browser caching
and no bulk tile download. See the [official Leaflet reference](https://leafletjs.com/reference.html)
and [OSM tile policy](https://operations.osmfoundation.org/policies/tiles/).
Tile failure is explicit; coordinates remain usable. An optional public tile URL
is configured at build time; retain appropriate provider attribution.

`backend/tests/pvgis_fixture.py` generates **synthetic** PVGIS-shaped sawtooth
test inputs. It is only injected through httpx MockTransport in tests, never
selected by production configuration. Actual network verification and browser
cache provenance are recorded separately in `milestone-5-results.md`.
