"""Synthetic fixtures only: ordering, timestamp integration and data-domain isolation."""
import asyncio
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.live import Channel, DemoService, DemoStore, Reading, TelemetryConflict, TelemetryPacket, make_live_router
from app.main import create_app
from app.reconcile import DEFAULT_WORKBOOK
from app.workbook import import_workbook


T = datetime(2026, 10, 26, 10, tzinfo=timezone.utc)


def packet(seq=0, seconds=0, watts=100., session="boot-a", **channels):
    supplied = {} if watts is None else {"active_power": {"value": watts, "unit": "W", "quality": "synthetic"}}
    return TelemetryPacket.model_validate(dict(schema_version=1, source_kind="demo", device_id="demo-total",
        session_id=session, sequence=seq, measured_at=T+timedelta(seconds=seconds), measurement_quality="synthetic",
        power_basis="instantaneous_sample", channels={"aggregate": {**supplied, **channels}}))


class DemoTelemetryTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/"demo.sqlite3"
        self.store = DemoStore(self.path)
        self.store.begin(T, "boot-a")

    def receive(self, seq=0, seconds=0, watts=100., **channels):
        return self.store.receive(packet(seq, seconds, watts, **channels), received_at=T+timedelta(seconds=seconds))

    def test_contract_optional_channels_units_and_no_vi_inference(self):
        self.receive(watts=None, voltage={"value":230.,"unit":"V","quality":"synthetic"}, current={"value":2.,"unit":"A","quality":"synthetic"})
        state=self.store.snapshot(T)
        self.assertIsNone(state["current_power_w"])
        self.assertIsNone(state["energy"]["covered_wh"])
        self.assertEqual(state["session"]["last"]["channels"]["aggregate"]["voltage"]["value"],230)
        # Even V/I/PF supplied does not create a missing active-power reading.
        self.receive(1,1,None,power_factor={"value":.9,"unit":"1","quality":"synthetic"})
        self.assertIsNone(self.store.snapshot(T+timedelta(seconds=1))["current_power_w"])

    def test_reject_wrong_units_nan_invalid_ranges_untrusted_fields(self):
        base=packet().model_dump(mode="json")
        for field,value in (("voltage",{"value":230.,"unit":"kV","quality":"synthetic"}),
                            ("active_power",{"value":float('nan'),"unit":"W","quality":"synthetic"}),
                            ("power_factor",{"value":1.1,"unit":"1","quality":"synthetic"}),
                            ("current",{"value":-1.,"unit":"A","quality":"synthetic"}),
                            ("active_power",{"value":1.,"unit":"W","quality":"invalid"}),
                            ("active_power",{"value":None,"unit":"W","quality":"synthetic"})):
            data={**base,"channels":{"aggregate":{field:value}}}
            with self.subTest(field=field,value=value),self.assertRaises(ValidationError):TelemetryPacket.model_validate(data)
        for change in ({"device_id":"esp32"},{"source_kind":"hardware"},{"received_at":T.isoformat()},
                       {"schema_version":2},{"sequence":True},{"sequence":2**64},{"measurement_quality":"measured"},
                       {"measured_at":"2026-10-26T10:00:00"},{"channels":{"floor_1":{}}}):
            with self.subTest(change=change),self.assertRaises(ValidationError):TelemetryPacket.model_validate({**base,**change})

    def test_hand_calculated_instantaneous_trapezoids(self):
        # 100 -> 300 W in 2 s: 400 Ws. 300 -> 100 W in 3 s: 600 Ws.
        self.receive(0,0,100.);self.receive(1,2,300.);self.receive(2,5,100.)
        state=self.store.snapshot(T+timedelta(seconds=5))
        self.assertAlmostEqual(state["energy"]["covered_wh"],1000/3600,places=12)
        self.assertEqual(state["energy"]["covered_seconds"],5)
        self.assertEqual(state["energy"]["uncovered_seconds"],0)
        self.assertIsNone(state["energy"]["reported_counter_delta_wh"])
        self.assertEqual(state["session"]["last_received_at"],(T+timedelta(seconds=5)).isoformat())

    def test_missing_invalid_power_and_long_gap_not_integrated(self):
        self.receive(0,0,100.);self.receive(1,1,100.)
        self.receive(2,2,None,active_power={"value":None,"unit":"W","quality":"invalid"})
        self.receive(3,3,100.);self.receive(4,20,100.);self.receive(5,21,100.)
        energy=self.store.snapshot(T+timedelta(seconds=21))["energy"]
        self.assertAlmostEqual(energy["covered_wh"],200/3600)
        self.assertEqual(energy["covered_seconds"],2)
        self.assertEqual(energy["uncovered_seconds"],19)
        self.assertEqual(energy["gaps"],3)
        self.assertEqual(energy["status"],"partial_coverage")
        self.assertEqual([p["connects_previous"] for p in self.store.snapshot(T+timedelta(seconds=21))["recent"]],[False,True,False,False,False,True])

    def test_missing_quality_sequence_gap_and_reconnect(self):
        self.receive(0,0,100.);self.receive(2,1,100.) # sequence loss: exclude even a short gap
        self.receive(3,2,None,active_power={"value":None,"unit":"W","quality":"missing"})
        self.assertIsNone(self.store.snapshot(T+timedelta(seconds=2))["current_power_w"])
        self.assertEqual(self.store.snapshot(T+timedelta(seconds=20))["connection_state"],"disconnected")
        self.receive(4,21,100.);self.receive(5,22,100.)
        state=self.store.snapshot(T+timedelta(seconds=22))
        self.assertEqual(state["connection_state"],"connected")
        self.assertAlmostEqual(state["energy"]["covered_wh"],100/3600)
        self.assertEqual(state["energy"]["gaps"],3)

    def test_exact_duplicates_idempotent_conflicts_and_ordering(self):
        p=packet();self.store.receive(p,received_at=T)
        self.assertEqual(self.store.receive(p,received_at=T+timedelta(seconds=60))["status"],"duplicate")
        self.assertEqual(self.store.snapshot(T+timedelta(seconds=60))["session"]["last_received_at"],T.isoformat())
        with self.assertRaises(TelemetryConflict):self.receive(0,0,200.)
        self.receive(2,2,100.)
        with self.assertRaises(TelemetryConflict):self.receive(1,1,100.)
        with self.assertRaises(TelemetryConflict):self.receive(3,2,100.)
        with self.assertRaises(TelemetryConflict):self.store.receive(packet(3,3),received_at=T-timedelta(seconds=1))
        self.assertEqual(self.store.snapshot(T+timedelta(seconds=2))["session"]["accepted_packets"],2)

    def test_stale_disconnect_stopped_no_zero_or_tail_energy(self):
        self.receive()
        for seconds,status in ((5,"connected"),(6,"stale"),(16,"disconnected")):
            state=self.store.snapshot(T+timedelta(seconds=seconds));self.assertEqual(state["connection_state"],status)
            self.assertEqual(state["current_power_w"],100 if status=="connected" else None)
            self.assertIsNone(state["energy"]["covered_wh"])
            self.assertEqual(state["session"]["last"]["channels"]["aggregate"]["active_power"]["value"],100)
        self.store.stop(T+timedelta(seconds=1))
        self.assertIsNone(self.store.snapshot(T+timedelta(seconds=1))["current_power_w"])

    def test_waiting_without_readings_eventually_disconnected(self):
        self.assertEqual(self.store.snapshot(T)["connection_state"],"waiting")
        self.assertEqual(self.store.snapshot(T+timedelta(seconds=16))["connection_state"],"disconnected")

    def test_counter_delta_separate_and_reset_requires_new_boot(self):
        self.receive(0,0,100.,cumulative_energy={"value":1000.,"unit":"Wh","quality":"synthetic"})
        self.receive(1,1,100.,cumulative_energy={"value":1001.,"unit":"Wh","quality":"synthetic"},reported_relay_state="off")
        state=self.store.snapshot(T+timedelta(seconds=1))
        self.assertEqual(state["energy"]["reported_counter_delta_wh"],1)
        self.assertAlmostEqual(state["energy"]["covered_wh"],100/3600)
        self.assertEqual(state["session"]["last"]["channels"]["aggregate"]["reported_relay_state"],"off")
        with self.assertRaises(TelemetryConflict):self.receive(2,2,100.,cumulative_energy={"value":0.,"unit":"Wh","quality":"synthetic"})

    def test_restart_persistence_new_boot_isolation_and_old_boot_rejection(self):
        self.receive(0,0,100.);self.receive(1,1,300.)
        restarted=DemoStore(self.path);restarted.interrupt(T+timedelta(seconds=2))
        old=restarted.snapshot(T+timedelta(seconds=2))
        self.assertFalse(old["running"]);self.assertEqual(old["session"]["stop_reason"],"backend_restarted")
        self.assertAlmostEqual(old["energy"]["covered_wh"],200/3600)
        self.assertEqual(len(old["recent"]),2)
        restarted.begin(T+timedelta(seconds=3),"boot-b")
        restarted.receive(packet(0,3,200.,session="boot-b"),received_at=T+timedelta(seconds=3))
        self.assertIsNone(restarted.snapshot(T+timedelta(seconds=3))["energy"]["covered_wh"])
        with self.assertRaises(TelemetryConflict):restarted.receive(packet(2,4),received_at=T+timedelta(seconds=4))
        with self.assertRaises(TelemetryConflict):restarted.begin(T+timedelta(seconds=4),"boot-c")

    def test_packet_age_session_bounds_retention_keeps_aggregate(self):
        self.store=DemoStore(self.path,max_packets=2,max_sessions=2,retention_seconds=10)
        for i in range(4):self.receive(i,i,100.)
        state=self.store.snapshot(T+timedelta(seconds=3));self.assertEqual(len(state["recent"]),2)
        self.assertAlmostEqual(state["energy"]["covered_wh"],300/3600)
        with self.assertRaises(TelemetryConflict):self.receive(0,0,100.) # pruned duplicate, not re-accepted
        with self.assertRaises(TelemetryConflict):self.store.receive(packet(4,4),received_at=T+timedelta(seconds=40))
        self.assertEqual(len(self.store.snapshot(T+timedelta(seconds=20))["recent"]),0)
        self.store.stop(T+timedelta(seconds=21))
        self.store.begin(T+timedelta(seconds=22),"boot-b");self.store.stop(T+timedelta(seconds=23));self.store.begin(T+timedelta(seconds=24),"boot-c")
        with closing(self.store.connect()) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM demo_sessions').fetchone()[0],2)
            self.assertLessEqual(db.execute('SELECT COUNT(*) FROM demo_packets').fetchone()[0],2)

    def test_sse_frame_and_deliberate_source_lifecycle(self):
        async def verify():
            service=DemoService(self.store)
            router=make_live_router(service)
            endpoint=next(r.endpoint for r in router.routes if r.path.endswith('/events'))
            class Request:
                async def is_disconnected(self):return False
            response=await endpoint(Request());iterator=response.body_iterator
            frame=await anext(iterator);await iterator.aclose()
            self.assertEqual(response.media_type,'text/event-stream')
            self.assertTrue(frame.startswith('event: telemetry\ndata: '))
            body=json.loads(frame.split('data: ',1)[1]);self.assertEqual(body['source_kind'],'demo')
            self.assertIsNone(service.task) # observing never starts generation
        asyncio.run(verify())


class LiveAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.source=import_workbook(DEFAULT_WORKBOOK)

    def test_demo_lifecycle_restart_and_historical_financial_isolation(self):
        with TemporaryDirectory() as folder:
            database=Path(folder)/'scenario.sqlite3';demo=Path(folder)/'demo.sqlite3'
            app=create_app(source_loader=lambda _:self.source,db_path=database,demo_db_path=demo)
            with TestClient(app) as client:
                self.assertFalse(client.get('/api/live/demo/state').json()['running'])
                before=client.get('/api/overview?scenario=S2').json()
                economics=client.get('/api/economics?scenario=S2&baseline=S0').json()
                db_hash=sha256(database.read_bytes()).hexdigest()
                self.assertEqual(client.post('/api/live/demo/start').status_code,200)
                self.assertEqual(client.post('/api/live/demo/start').status_code,409)
                state=client.get('/api/live/demo/state').json()
                self.assertEqual(state['source_kind'],'demo');self.assertGreaterEqual(state['session']['accepted_packets'],1)
                session=state['session']['session_id']
                self.assertEqual(client.post('/api/live/demo/stop').status_code,200)
                stopped=client.get('/api/live/demo/state').json();self.assertIsNone(stopped['current_power_w'])
                self.assertEqual(stopped['recent'][0]['power_w'],100)
                self.assertEqual(client.get('/api/overview?scenario=S2').json(),before)
                self.assertEqual(client.get('/api/economics?scenario=S2&baseline=S0').json(),economics)
                self.assertEqual(sha256(database.read_bytes()).hexdigest(),db_hash)
                for url in ('/api/live/switch','/api/live/demo/relay','/api/devices/command','/api/live/hardware/telemetry'):
                    self.assertEqual(client.post(url,json={'relay':True}).status_code,404)
                self.assertEqual(client.post('/api/overview',json={'telemetry':state}).status_code,405)
            with TestClient(create_app(source_loader=lambda _:self.source,db_path=database,demo_db_path=demo)) as client:
                state=client.get('/api/live/demo/state').json()
                self.assertFalse(state['running']);self.assertEqual(state['session']['session_id'],session)
                self.assertEqual(state['recent'][0]['power_w'],100)

    def test_demo_database_cannot_equal_authoritative_storage(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'scenarios.sqlite3'
            with self.assertRaises(ValueError):create_app(db_path=path,demo_db_path=path)


if __name__=='__main__':unittest.main()
