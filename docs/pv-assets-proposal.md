# PV assets and meter extension proposal

Requirements recorded 2026-10-26; implemented as custom scenarios in milestone
4, after the separate 4A persistence gate. The protected `workbook_baseline`
S0–S3 remains unchanged. See `milestone-4-results.md` for actual verification.

## Proposed data model

| Entity | Minimal fields |
| --- | --- |
| `PVAsset` | `id`, `name`, `mounting` (`rooftop`/`ground`), `location` (lat/lon/timezone/status), `capacity_kwp`, `module_count`, `module_rating_kw`, `tilt_deg`, `azimuth_deg` + convention, `production_source` (provider/file, dataset/period, units, AC/DC basis, losses/clipping already included, provenance/status), `inverter_kw`, `area_constraints`, `costs`, `enabled` |
| `AreaConstraints` | `kind`, total/usable m², module dimensions, ground-only row pitch/spacing, setbacks/access, packing method and explicit assumptions. Roof and land use distinct IDs/budgets. |
| `MeterConnection` | `meter_id`, `connection_mode` (`behind_building_meter`/`separate_export_meter`), `asset_ids`, shared AC `export_limit_kw`, `eligibility_status`, evidence/reference. Building tariff and plant sale agreement are separate references. |
| `SaleTerms` | Meter and eligible asset IDs, price/currency/unit/period, gross/net tax basis, `verification_status`, source/evidence. Price nullable with missing status; no inherited workbook price. |
| `AssetCosts` | Capex basis, O&M, land lease, connection fees, recurring costs, replacement/life; currency/period, cost-basis treatment for disabled assets, verification/source. Unknown is not zero. |
| `ScenarioSnapshot` | `id`, name, revision/schema version, asset copies/overrides including enabled states, per-plant connection mode and meter assignment, battery/dispatch, tariff/sale terms, all assumptions, saved timestamp/hash. Edits create a distinct revision; no shared mutable asset state. |
| `ScenarioResult` | Snapshot hash, source/time basis, per-asset AC production, per-meter import/export, clipping/curtailment, PV allocations, building bill, plant sales by meter, plant operating costs, combined net energy expenditure, lifecycle finance and quality/verification flags. |

Three distinct identities are reserved: `existing_rooftop`, `added_rooftop`,
`ground_plant`. Missing design metadata for existing assets remains explicitly
unknown. No ground capacity, location, land, inverter, price or eligibility is
assumed. A future ground asset is not enabled until the scenario explicitly
configures it. A shared meter cap applies to the aggregate on that meter,
not independently to every asset.

## UI placement

- **Solar Explorer → Assets:** separate cards for both rooftops and the ground
  plant; location/source/design, enablement, capacity/module count, inverter
  and independent roof/land layout constraints.
- **Scenarios and EMS → Simulation assumptions:** an explicit **Connection
  mode** selector with **Behind the building meter** and **Separate export
  meter** choices, meter export cap, sale terms/status and dispatch. Save each
  scenario snapshot separately; changing mode marks prior results stale until
  recomputed. Both choices are simulations, never approval indicators.
- **Economics:** building import charges/export credit/bill, plant sales by
  meter, plant operating costs and combined expenditure; separate capex/NPV
  view. Behind-meter plant export attribution is clearly already in the bill.
- **Overview:** compact asset/meter scope, separate building/plant ledgers and
  curtailment summaries when viewing custom results. The protected Overview
  keeps its baseline accounting and links to the implemented custom editor.
  It does not invent a ground plant inside S0–S3.
- **Live Loads:** physical controls, confirmed device state and acknowledgments
  only. Simulation inputs never send device commands.

## Staged delivery

1. Record this proposal and methodology now.
2. Complete baseline FastAPI + React Overview, retaining S0–S3 regression checks
   and separate rooftop identities, source flags and financial labels.
3. Implement scenario snapshots, the new asset and both connection modes in
   a dedicated extension. Test mode switching/isolation, exact per-meter energy
   conservation, no double sale/self-use counting, independent building demand
   under separate metering, shared caps and curtailment, missing sale terms,
   cost ledgers and independent roof/land constraints before enabling the UI.

All three stages above have now been performed. The concrete snapshot stores
`schema_version`, `base_scenario`, complete workbook-derived `inputs`, separate
`asset_enabled` flags, `building_export_limit_kw` and strict `ground` design/
source/cost terms. IDs remain `existing_rooftop`, `added_rooftop`, `ground_plant`.
SQLite revisions/results and immutable production records provide persistence.
Rooftop design metadata missing from the source stays unknown; this milestone
does not fabricate new rooftop orientation/location production. Ground production
has its own validated file or explicit hypothetical source. Backend data models
and production schemas are in `scenarios.py` and `pv_assets.py`; source/meter
adapters can extend them in later milestones.
