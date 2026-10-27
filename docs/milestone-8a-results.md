# Milestone 8A — Live Loads foundation, synthetic demo only

Completed 2026-10-26 in the local repository. No hosted deployment or physical
hardware integration. The workbook, reference images, protected engine and
S0–S3 outputs are unchanged. Existing custom scenarios, production/PVGIS, FX,
Load Analysis and EMS retain their calculation/storage paths.

## Implemented behavior and flow

Deliberate **Start demo** → local async synthetic producer → strict v1 packet
validation → separate bounded demo SQLite transaction/energy integration →
read-only FastAPI snapshot/SSE → React **Live loads** (`/#live`). **Stop demo**
cancels generation; it does not switch a relay. No automatic activation on
page load, navigation, network reconnect, hardware absence or backend restart.

Main files:

- `backend/app/live.py`: strict reading/channel/packet contract, server receipt
  time, sequence/boot validation, idempotent retained retries, bounded storage,
  gap-aware energy, source freshness, explicit producer lifecycle and SSE.
- `backend/app/main.py`: independent demo service/router and startup/shutdown
  handling; no changes to protected calculation/import/reconciliation rules.
- `frontend/src/LiveLoads.tsx`: dedicated labelled demo view, controls, connection
  versus stream state, age, current/last-known power, covered session energy,
  recent gap-preserving chart, optional channel availability and provenance.
- `backend/tests/test_live.py`, `frontend/tests/live-loads.cjs`: deterministic
  synthetic receiver fixtures and actual local producer/SSE browser checks.
- `live-device-contract.md`: complete packet/time/unit/quality, integration,
  retention and hardware-decision contract. README has exact run/test commands.

The local pattern is 100/200/300/200 W, nominally one sample each second, with
actual timestamps. One aggregate channel only; no generated V/I/PF/counter or
appliance measurements. Optional supplied fields are validated independently.
Active power is never synthesized from V/I, with or without supplied PF.
Reported relay state is visibly separate from measured individual operation;
the default report is unknown and individual operation is unavailable.

Default demo database: `data/local/demo-telemetry.sqlite3`, independent of
scenario/PVGIS/FX storage; equal resolved paths are rejected. Adapter entry
point `DemoStore.receive` accepts validated local demo packets; there is no
network hardware-ingestion endpoint. There are no relay/device commands.

Integration uses trapezoids only between consecutive valid instantaneous
active-power samples at most 5 seconds apart. Sequence loss, invalid/missing
power and longer gaps exclude the complete segment. No leading/trailing or
cross-boot extrapolation. Covered energy is nullable until a valid segment;
display coverage/excluded time/gaps. Optional source-counter deltas remain
separate, never added to the estimate. Current power becomes null when stale,
stopped or disconnected; last-known readings retain source timestamps/quality.

Retention: at most 3,600 packets, no raw packet older than 24 hours on the next
operation, 32 count-bounded session summaries; latest-session chart at most
120 points. Accumulated coverage/high-water persist after packet pruning.
Restart closes an interrupted producer, retaining the old boot without resuming.

## Checks actually performed

| Check | Observed result |
| --- | --- |
| Full Python suite | PASS: 89 tests, including 14 new live/demo tests and all 75 prior regressions |
| Hand-calculated energy | PASS: 100→300 W over 2 s, then 300→100 W over 3 s = 1,000/3,600 Wh; gap segments excluded |
| Receiver/channel validation | PASS: optional/missing/invalid fields, exact units/ranges, nonfinite values, timezone, source/device/version, strict sequence and unexpected properties |
| Ordering and freshness | PASS: exact/conflicting/pruned duplicates, lower sequence, clock/order checks, sequence gaps, stale/disconnected/reconnect, waiting timeout, retained last-known power |
| Persistence/retention | PASS: reopen, interrupted boot/new boot isolation, old boot rejection, packet age/count and session bounds, retained energy after pruning |
| Actual backend process restart | PASS: interrupted Uvicorn while demo running, reopened same SQLite; same boot/energy retained, current power null, stop reason `backend_restarted`, no automatic resume |
| Domain isolation | PASS: identical parsed Overview/economics JSON before/after demo; scenario/PVGIS/FX SQLite hash unchanged by demo API test; hardware ingestion/command routes absent |
| Full baseline reconciliation | PASS: 175,913 comparisons, all 48 monthly scenario bills and physical checks |
| Frontend production build | PASS: TypeScript and Vite; no new dependency |
| Live Loads browser | PASS: 7 recorded workflow groups, actual local demo/SSE, deliberate start/stop, increasing sequence/energy, reload, offline/reconnect and real retry recovery |
| UI edge states | PASS: delayed actual loading; explicitly labelled synthetic empty/stale/disconnected/invalid/V-I-only/relay-on fixtures; intercepted HTTP/SSE failure, no automatic source activation |
| Visual inspection | Desktop 1512px and mobile 390px screenshots inspected; mobile chart scale adjusted; no horizontal overflow at 390px |
| Prior browser regressions | PASS: Overview, scenario 4A/4B, Solar Explorer, Economics/FX, Load Analysis and battery EMS scripts |
| Dependency/source checks | `pip check`, Python compileall passed; original workbook and both reference SHA-256 values match the audit |

Baseline tolerances are unchanged. Maximum monthly scenario bill difference
remains 5.82e-10 THB; maximum annual monetary difference 2.55e-8 THB. Telemetry
hand examples use 1e-12 Wh decimal-place checks; production timing is actual
server timing, not an asserted exact one-second energy fixture.

Generated/ignored artifacts: `frontend/test-results/live-checks.json`,
`live-desktop.png`, `live-mobile.png`, `live-mobile-viewport.png`,
`live-stale-fixture.png`; `data/processed/live-restart-check.json` and existing
`reconciliation.json`. QA used `solar-live-qa.sqlite3` for the retained real
PVGIS/FX caches and a separate `live8a-qa-demo.sqlite3` for synthetic telemetry.
Solar/FX browser regressions used previously real fetched caches, not a new
live provider check in 8A; failure/quality UI fixtures are explicitly identified.
Local QA servers are stopped after verification.

## Limits and next milestone

This is one local synthetic aggregate device, single backend process and
same-origin local UI. It is not hardware, replay, a metering calibration,
complete-session energy accounting, long-term historian, hardware authentication
or safe electrical control implementation. Start/stop are demo lifecycle only.
No frontend calculations feed historical finance. Retained summaries can exceed
the raw chart window and expire by count; old sessions have no archive browser.

Before 8B, obtain actual measurement scope/channels, sensor/meter and calibration,
electrical isolation, ESP32/transport/authentication, clocks/boot/retry/counters
and retention policies. If switching is requested, obtain verified GPIO/polarity,
relay/load ratings, protection, safe states, acknowledgement/interlocks and
operator authority. The detailed checklist is in `live-device-contract.md`;
none of those choices has been invented. Existing historical tariff, source,
finance/PV feasibility and retrospective EMS limitations still apply.
