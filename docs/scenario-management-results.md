# Custom scenario deletion and explicit PV sizing

Completed locally on 2026-10-26 at the user's request. Settings & Data is removed
from the application; no navigation, component, stylesheet, router, catalogue
implementation or dedicated catalogue tests remain. `/api/settings` is 404 and
absent from OpenAPI. The former milestone-9 document is explicitly historical.
Live Loads/hardware remain deferred. No original source file was modified.

## Implemented behavior

**Custom scenario deletion:** select a saved custom scenario, choose Delete,
inspect its saved name/revision and confirm or cancel. Delete removes that
scenario's identity, all revisions and calculated scenario results transactionally.
Unsaved editor changes are discarded only after successful confirmation. The
editor/results clear and the list refreshes. Protected S0–S3, other scenarios,
shared production/PVGIS/FX records and independent EMS comparison archives remain.
Retained EMS archives have their own frozen snapshots and become historical
after source deletion; deletion does not erase their independent results.

`DELETE /api/scenarios/{id}` requires JSON `expected_revision` (strict positive
integer). Built-ins are 403, missing IDs 404, changed revisions 409. Deletion
does not need a working workbook or trigger any simulation. A publication-time
existence/revision check prevents an in-flight calculation from recreating orphan
results after deletion. No existing user scenario is automatically deleted.

**PV size controls:** each rooftop has direct capacity or integer panel-count ×
Wp mode. Added rooftop also retains the original area-based formula. Python
resolves/saves DC kWp; client numbers are visibly previews only. Existing array
module count/rating remain unknown until explicitly supplied. Added rating is
independent of existing rating. A design edit creates a stale revision; calculate
only after saving. Incomplete module designs may be saved as drafts but enabled
incomplete designs cannot produce results.

Added panel mode checks `count × module surface <= usable roof <= declared roof`.
The workbook's area formula still retains 135 × 2.6 = 351 m² against its 350 m²
budget; no baseline correction or silent count reduction is applied. New explicit
count mode rejects that violation until the user changes count/area. Direct
capacity does not assert panel count or physical fit; existing roof occupancy,
spacing/structure/shading remain unverified. Ground land is an independent budget.

Ground PV has a persisted capacity/panel sizing selector. Panel mode derives
kWp from count × per-panel kW; direct mode retains matching count/rating validation
for physical layout. Inverter AC limits, per-meter export caps and curtailment,
both connection modes, source losses/clipping and finance rules remain in the
existing engine. Counts never become a constant output command. Explicit plant
costs and sale terms do not automatically change when size changes.

PVGIS attachments must match count-derived rooftop capacity. Wrong attachments
are rejected without changing the scenario. Resizing an attached design requires
matching production before calculation; immutable sources are never silently
rescaled. A deliberate attachment while using the area formula selects explicit
capacity mode. Clipped-file reference capacity/inverter constraints still apply.

## Main files and data flow

- `frontend/src/RooftopControls.tsx`: independent sizing modes and design previews;
  `GroundControls.tsx`: ground selector, derived preview and source import reference.
- `frontend/src/ScenarioView.tsx`: versioned save/recalculate and named delete
  confirmation/cancel, with cleared results after successful deletion.
- `backend/app/pv_sizing.py`: optional schema-3 sizing metadata, strict panel
  values, Python Decimal capacity and explicit roof checks; old snapshots without
  metadata keep their behavior. No protected workbook dataclass/calculation edit.
- `scenarios.py` / `scenario_api.py`: atomic, revision-guarded deletion and saved
  normalized inputs. `metered.py` validates sizing before dispatch; `solar_api.py`
  preserves source binding. `pv_assets.py` resolves module-mode ground capacity.

Draft controls → saved revision with Python-resolved inputs → unchanged physical/
meter/financial engine → revision-bound results. Delete has a separate transaction
and never changes shared sources. No dependencies or database migration added.

## Verification actually performed

| Check | Result |
| --- | --- |
| Full Python suite | PASS: 99 tests = 89 retained prior tests + 10 new management/sizing tests; 6 tests for the removed catalogue were removed with it |
| Protected reconciliation | PASS: 175,913 comparisons, all 48 monthly S0–S3 bills and physical checks; original results unchanged |
| Deletion | PASS: revisions/results removed, other scenarios/shared production and EMS identities retained, reopen/restart absent, built-in/missing/stale revision guards |
| Calculation/delete race | PASS: deletion during calculation cannot recreate orphan results |
| Panel sizing | PASS: strict counts/rating/modes, 130×550 Wp = 71.5 kWp, authoritative resolution despite conflicting client capacity, draft/save/reopen/stale/recalculate and changed PV/bill |
| Physical constraints | PASS: explicit added-roof violation rejected, area-based baseline preserved, independent existing rating, ground derived sizing/land constraints and physical checks |
| Production binding | PASS: synthetic-provider mismatch rejected, matching PVGIS attachment accepted, later resize rejected until matching production; old source capacity unchanged |
| Frontend build | PASS: TypeScript and Vite production build, no new dependency |
| New browser workflow | PASS: 5 recorded groups on actual Python APIs, panel/rating previews and saved values, count-change bills, roof rejection/recovery, separate-meter hypothetical ground, cancellation/confirmation/deletion/reload, isolation and removed page/API |
| Existing browser regressions | PASS: Overview, scenarios 4A/4B, Solar Explorer, Economics/FX and battery EMS scripts |
| Visual inspection | Desktop 1512px/mobile 390px sizing and delete confirmation inspected; no horizontal page overflow; editor aligned to content to prevent a long scenario list stretching the delete panel |
| Environment/source checks | `pip check` and Python compileall passed; workbook and both original reference SHA-256 values match the audit |

Browser fixtures created/deleted only their own named QA scenarios in the local
QA database. Other pre-existing scenario records were preserved. A generated
ground profile was explicitly hypothetical. PVGIS/FX regression workflows used
previously real fetched caches; no new live-provider validation is claimed here.
Source-binding unit provider responses are explicitly synthetic fixtures.

Baseline tolerances remain 1e-6 kW/kWp, 1e-5 kWh and 0.01 THB (other existing
fraction/finance tolerances unchanged). Maximum monthly bill difference remains
5.82e-10 THB and annual monetary difference 2.55e-8 THB. Panel surface uses a
1e-6 m² tolerance; attached rooftop capacity matching uses 1e-8 kWp.

Generated/ignored browser artifacts: `scenario-management-checks.json`,
`pv-sizing-desktop.png`, `pv-sizing-mobile.png`, `pv-sizing-mobile-viewport.png`,
`scenario-delete-desktop.png`, `scenario-delete-mobile.png`. Reconciliation is in
`data/processed/reconciliation.json`. README contains exact run/test commands.
QA servers are stopped after verification.

## Limits and next work

Deletion is irreversible and does not offer undo; shared source garbage
collection and EMS archive deletion are separate actions, not implied here.
Panel sizing is a simulation assumption, not a measured layout or hardware
controller. Counts/rating alone do not establish roof safety, strings, MPPT,
shading or eligibility. The existing-cost exclusion and explicit plant-cost
finance conventions remain visible and require deliberate user inputs.

Next optional analysis milestone: compare several explicitly configured PV sizes
under the same load/tariff/source/finance assumptions, with a clear feasibility
status, rather than assert an optimum from these controls alone. Hardware and ML
remain deferred until separately scoped.
