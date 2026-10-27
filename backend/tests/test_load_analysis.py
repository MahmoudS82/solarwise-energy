"""7A gate: range/floor aggregation, area-preserving duration, AC source limits."""
from collections import Counter
from dataclasses import replace
from datetime import date
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient
from app.load_analysis import analyse,import_ac,parse_floors
from app.main import create_app
from app.reconcile import DEFAULT_WORKBOOK
from app.workbook import import_workbook


class LoadAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source=import_workbook(DEFAULT_WORKBOOK);cls.ac=import_ac(cls.source)

    def test_whole_year_energy_duration_and_monthly_source_reconciliation(self):
        result=analyse(self.source,date(2019,1,1),date(2019,12,31),parse_floors('all'),ac=self.ac)
        expected=fsum(h.building_kw for h in self.source.hours)
        self.assertAlmostEqual(result['summary']['energy_kwh'],expected,places=7)
        self.assertEqual(result['summary']['duration_hours'],8760)
        self.assertAlmostEqual(fsum(m['energy_kwh'] for m in result['monthly']),expected,places=7)
        curve=result['duration_curve'];self.assertEqual(len(curve['steps']),8760)
        self.assertAlmostEqual(fsum((s['to_hour']-s['from_hour'])*s['power_kw'] for s in curve['steps']),expected,places=7)
        self.assertLess(abs(curve['energy_residual_kwh']),1e-7)
        self.assertTrue(all(a['power_kw']>=b['power_kw'] for a,b in zip(curve['steps'],curve['steps'][1:])))
        self.assertAlmostEqual(result['summary']['load_factor'],expected/8760/max(h.building_kw for h in self.source.hours))

    def test_date_and_multiple_floor_filters_preserve_original_flags(self):
        result=analyse(self.source,date(2019,2,10),date(2019,2,12),(1,3),date(2019,2,11),self.ac)
        rows=[h for h in self.source.hours if date(2019,2,10)<=h.timestamp.date()<=date(2019,2,12)]
        self.assertEqual(result['summary']['duration_hours'],72)
        self.assertAlmostEqual(result['summary']['energy_kwh'],fsum(h.floor_kw[0]+h.floor_kw[2] for h in rows))
        counts=dict(Counter(h.floor_sources[f] for h in rows for f in (0,2)))
        self.assertEqual(result['quality']['selected_floor_hour_counts'],counts)
        self.assertEqual(len(result['profile']),24)
        self.assertEqual(result['profile'][0]['floor_sources'],{'1':rows[24].floor_sources[0],'3':rows[24].floor_sources[2]})
        self.assertIsNone(result['monthly'][0]['ac_kwh'])
        self.assertIsNone(result['ac']['selected_full_year_ac_kwh'])

    def test_coincident_peak_is_not_sum_of_independent_peaks(self):
        # Explicit synthetic opposing floor peaks, not source measurements.
        original=self.source.hours[:2]
        hours=tuple(replace(h,building_kw=10.,floor_kw=p) for h,p in zip(original,[(10.,0.,0.,0.,0.,0.,0.),(0.,10.,0.,0.,0.,0.,0.)]))
        source=replace(self.source,hours=hours)
        result=analyse(source,date(2019,1,1),date(2019,1,1),(1,2))
        self.assertEqual(result['summary']['peak_kw'],10)
        self.assertEqual(result['peaks']['sum_selected_individual_floor_peaks_kw'],20)
        self.assertEqual(result['summary']['energy_kwh'],20)

    def test_ac_literals_units_and_period_availability(self):
        with self.assertRaises(ValueError):import_ac(replace(self.source,sha256='different source'))
        self.assertAlmostEqual(self.ac['annual_building_ac_kwh'],1203145.706412785,places=5)
        whole=analyse(self.source,date(2019,1,1),date(2019,1,31),parse_floors('all'),ac=self.ac)
        self.assertAlmostEqual(whole['monthly'][0]['ac_kwh'],87072.8025764191)
        partial=analyse(self.source,date(2019,1,2),date(2019,1,31),parse_floors('all'),ac=self.ac)
        self.assertIsNone(partial['monthly'][0]['ac_kwh'])
        floor=analyse(self.source,date(2019,1,1),date(2019,12,31),(1,),ac=self.ac)
        self.assertAlmostEqual(floor['ac']['selected_full_year_ac_kwh'],287531.041353104)
        self.assertTrue(all(m['ac_kwh'] is None for m in floor['monthly']))
        self.assertNotIn('ac_kw',floor['profile'][0])

    def test_invalid_floors_dates_and_no_silent_range_clipping(self):
        for raw in ('','0','8','1,1','x','1,2.5'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):parse_floors(raw)
        with self.assertRaises(ValueError):analyse(self.source,date(2019,2,1),date(2019,1,1),(1,))
        with self.assertRaises(ValueError):analyse(self.source,date(2018,12,31),date(2019,1,1),(1,))
        with self.assertRaises(LookupError):analyse(self.source,date(2020,1,1),date(2020,1,2),(1,))
        with self.assertRaises(ValueError):analyse(self.source,date(2019,1,1),date(2019,1,2),(1,),date(2019,1,3))

    def test_api_boundary_and_filter_contract(self):
        with TemporaryDirectory() as folder,TestClient(create_app(source_loader=lambda _:self.source,db_path=Path(folder)/'qa.sqlite3')) as client:
            data=client.get('/api/load-analysis?start=2019-04-01&end=2019-04-30&floors=2,4&day=2019-04-10')
            self.assertEqual(data.status_code,200,data.text[:200])
            self.assertEqual(data.json()['filters']['floors'],[2,4])
            self.assertEqual(client.get('/api/load-analysis?floors=8').status_code,422)
            self.assertEqual(client.get('/api/load-analysis?start=2020-01-01&end=2020-01-02').status_code,404)
            self.assertEqual(client.get('/api/load-analysis?start=bad').status_code,422)
            self.assertEqual(client.post('/api/load-analysis').status_code,405)


if __name__=='__main__':unittest.main()
