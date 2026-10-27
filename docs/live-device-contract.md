# Live device contract v1 — milestone 8A

Status: implemented **local synthetic demo only**. No hardware transport,
measurements, switching commands, GPIO assignments or electrical behavior.
`backend/app/live.py` owns validation, persistence, integration and demo SSE.
`frontend/src/LiveLoads.tsx` is a read-only telemetry view with deliberate demo
producer start/stop. Neither button switches a physical load.

## Data domains and adapter boundary

Historical workbook inputs, calculated scenarios/EMS, PVGIS historical modeling,
and live telemetry are separate domains. Demo records are stored exclusively in
`data/local/demo-telemetry.sqlite3` (override `CHAMCHURI_DEMO_DB`), never in the
scenario/PVGIS/FX database. Configuring the same resolved database is rejected.
There is no telemetry input to billing, load analysis, production or dispatch.

`DemoStore.receive(packet)` accepts and validates a packet dictionary or typed
packet. The local `DemoService` is its only runtime producer in this milestone.
This is the receiver/adapter seam for a later transport, **not** an implemented
ESP32 or general network-ingestion endpoint. A hardware adapter must explicitly
introduce hardware identity, measurement-quality semantics, authentication and
separate hardware storage; it cannot relabel records in this demo contract.
Version 1 rejects `source_kind=hardware`, unknown device IDs and appliance/floor
channels. Replay is not implemented. Demo never substitutes for disconnected
hardware, and a browser subscription never starts a producer.

## Packet schema

Example **synthetic fixture**, not a measurement:

```json
{
  "schema_version": 1,
  "source_kind": "demo",
  "device_id": "demo-total",
  "session_id": "example-boot-a",
  "sequence": 0,
  "measured_at": "2026-10-26T10:00:00Z",
  "measurement_quality": "synthetic",
  "power_basis": "instantaneous_sample",
  "channels": {
    "aggregate": {
      "active_power": {"value": 100.0, "unit": "W", "quality": "synthetic"},
      "reported_relay_state": "unknown"
    }
  }
}
```

All unknown properties are rejected. Contract/source/device/version are exact
literals. Session/boot ID: 1–64 ASCII letters, digits, `_` or `-`; runtime IDs
are newly generated UUID hex values. Sequence: strict integer 0..2^63−1, strictly
increasing within a boot (gaps allowed and flagged). No booleans as numbers.
`measured_at` must carry an explicit offset and is normalized to UTC. The source
declares instantaneous samples, not historical one-hour average power.

`received_at` is assigned by the backend, not accepted from the producer. Each
stored packet has a server receipt epoch; recent points expose its UTC ISO time.
The latest packet also has `session.last_received_at`. Newly accepted demo
samples must be within ±30 seconds of server time; this is a **local demo clock
policy**, not an assertion about a future sensor clock. Within-session measured
time must strictly increase and server receipt time cannot regress.

The `channels` map declares available channel identities; v1 allows exactly
`aggregate`, one synthetic total, never fabricated subloads. Each of these
readings is independently optional:

| Field | Exact unit | Valid domain |
| --- | --- | --- |
| `voltage` | V | finite, nonnegative |
| `current` | A | finite, nonnegative |
| `active_power` | W | finite, nonnegative consumption |
| `power_factor` | 1 | finite, 0..1 magnitude |
| `cumulative_energy` | Wh | finite, nonnegative, monotonic within boot |

Each supplied reading has `value`, `unit`, `quality`. Quality `synthetic` needs
a numeric value; `missing`/`invalid` require null and are retained explicitly.
Omitted/null readings are not supplied. Negative/bidirectional metering and PF
sign conventions need a future explicit contract extension. No implicit unit
conversion or power derivation occurs: **V×I does not become active power**,
even if PF is supplied; an explicit source active-power reading is required.

`reported_relay_state` is `on`, `off`, or `unknown` (default). It is a source
report, not a command acknowledgement, proof of current, or measured appliance
operation. This demo always reports unknown. Individual operation is unavailable
because the aggregate source has no individual sensors. There are no commands,
acknowledgements, pending-command states or real switching controls in 8A.

## Ordering, boot changes and persistence

Deliberate Start creates a boot and an async local producer; a second Start
returns 409. Stop cancels generation and closes the boot. New boots reset
integration/counter baselines and sequence; no energy spans boots. Late packets
cannot reactivate stopped/expired boots. Identical retained packet retries are
idempotent, including after stop, and never refresh the last-reading timestamp
or add energy. Conflicting retries are rejected. Lower sequences, repeated/
decreasing measurement times, backwards receipt clocks and unknown boots are
rejected without modifying state. Pruned duplicates below the persistent
high-water sequence are rejected as out-of-order/expired, never accepted anew.

Packet insert, session high-water and energy update are one SQLite transaction,
serialized in this single local service. Startup closes any interrupted running
boot; graceful shutdown closes its producer. **Neither restarts automatically.**
Opening Live Loads shows the last retained boot/last readings as disconnected;
Start creates a new boot. Reopening the database retains samples, flags, last
sequence and accumulated coverage. No multi-worker producer coordination is
implemented; run the documented single Uvicorn process, without `--workers`.

## Energy integration and gaps

Only consecutive sequence numbers with valid active-power samples at **both**
ends and `0 < Δt ≤ 5 seconds` contribute:

```text
covered_energy_Wh += (P_previous_W + P_current_W) / 2 * Δt_seconds / 3600
covered_seconds += Δt_seconds
```

This is a trapezoidal estimate between instantaneous synthetic samples, not
revenue-grade measured energy. A sequence gap, missing/invalid active power or
longer time separation excludes the **entire** segment, increments gap count
and adds its duration to `uncovered_seconds`. The first valid sample after a
gap begins a new segment; reconnecting never bridges the gap. Chart lines use
the same eligibility rule. No assumed power before the first or after the last
sample, no rectangular extrapolation and no cross-boot integration. Time since
the last sample is shown as age, not silently included in covered energy.

Before any covered segment, energy is null (`insufficient_samples`), not zero.
Afterward show `covered_segments_only` or `partial_coverage`; zero is valid only
if actual covered samples integrate to zero. Covered energy is **not a complete
session-energy claim**. Coverage totals describe time between accepted samples;
they exclude unobserved leading/trailing time. Counters/coverage survive packet
pruning, so their scope can exceed the visible chart window.

Hand-checkable synthetic example: 100 W at t=0, 300 W at t=2 s, 100 W at t=5 s
gives `(200×2 + 200×3)/3600 = 0.2777777778 Wh`, covering 5 seconds. A next sample
at t=20 s excludes all 15 seconds; it does not add 100×15/3600 Wh.

If supplied, cumulative energy is stored independently. Display its difference
between first and latest valid counter samples in this boot only after two
samples; show the first counter time. This counter can account for otherwise
missing power segments but is **never added to** integrated energy or silently
substituted for it. A decreasing counter rejects the packet and requires a new
boot; no invented rollover correction. Default demo supplies no counter.

## Freshness, streaming and bounded retention

- `GET /api/live/demo/state`: current snapshot and last retained demo session.
- `GET /api/live/demo/events`: read-only SSE `telemetry` events every second,
  same snapshot schema plus `server_time`, energy, policy and recent points.
  Browser reconnects its subscription; reconnecting never starts the demo.
- `POST /api/live/demo/start`, `POST /api/live/demo/stop`: local synthetic
  producer lifecycle only. No hardware ingest/control route exists.

Source connected: measurement age ≤5 s; stale: >5..15 s; disconnected: >15 s
or explicitly stopped. A started boot without samples is waiting for at most
15 s, then disconnected. Stream/HTTP availability and source freshness are
separate. Missing active power remains null even on a fresh connected packet.
Stale/stopped/disconnected `current_power_w` is null; last known values retain
their original timestamp/quality. The browser also advances server-reported
age and suppresses current power when offline or the SSE transport fails.
The SSE heartbeat does not manufacture a fresh device reading.

Defaults are fixed bounded policy: at most **3,600 packets globally**, no packet
older than **24 hours**, at most **32 session summaries**. Prune on receipt,
snapshot and lifecycle operations. Age deletion happens on the next operation
while idle; startup performs pruning. Session summaries are count-bounded and
retain accumulated energy/latest packet; they are not a full permanent archive
and can outlive raw-packet age retention. Recent UI shows at most 120 retained
points from the latest boot. Deletions free SQLite pages for reuse; there is no
unbounded packet/event/command log. This is local QA persistence, not a backup
or long-term hardware historian. Demo and future hardware need distinct stores.

## Synthetic generator

The only generated measurement is aggregate active power, repeating
**100, 200, 300, 200 W** at nominal one-second cadence. Actual server timestamps
determine integration; scheduling may vary. The four-step pattern demonstrates
streaming, chart changes and energy integration; it is not a building/load model.
No V, I, PF, cumulative counter, individual loads, sensor choice, mains voltage,
GPIO mapping or relay polarity is implied. No network provider is involved.

## Decisions required before 8B

Obtain and record actual hardware choices/evidence before implementation:

- What is measured: electrical/prototype scope, aggregate versus independent
  channels, consumption/export sign, sampling/averaging cadence and units.
- Sensor/meter make, calibration, accuracy, isolation, wiring and measurement
  quality/status behavior; valid active-power/PF measurement basis.
- ESP32 variant, transport (HTTP/MQTT/etc.), identity/authentication, network,
  TLS/secrets provisioning and hardware/demo storage separation.
- Device clock synchronization, boot/sequence persistence, offline buffering,
  retransmission, allowed timestamp drift and clock-reset behavior.
- Energy counter units/resolution/reset/rollover, integration/gap thresholds,
  stale/disconnect policy, storage retention and backup requirements.
- Whether switching is required; actual loads and ratings, relay/interface
  specification, **verified GPIO mappings and polarity**, electrical protection,
  safe startup/disconnect/failure states and responsible electrical review.
- Manual/automatic authority, command IDs, acknowledgements/timeouts, reported
  versus independently measured state, interlocks, override and access control.

None of these hardware choices is invented by 8A. Hardware control is a separate
milestone; retrospective battery EMS is not a physical device controller.
