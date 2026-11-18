"""Explicit synthetic-completion QA export; refuses the publication directory.

The production curve is the labelled S4 reconstruction. Inverter, layout,
export limits and source applicability below are hypothetical test assumptions.
No financial defaults, approved S4, live PVGIS or measurements are claimed.
"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.export_demo import ROOT, export_demo
from app.presets import PresetProductionConfirmation, production_input
from app.reconcile import DEFAULT_WORKBOOK
from app.scenarios import ScenarioStore
from app.workbook import import_workbook


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    output=args.output.resolve()
    allowed=(ROOT/'data/processed').resolve()
    if not output.is_relative_to(allowed) or output.name!='demo' or output.parent.name!='demo-data':
        parser.error('QA fixtures must remain inside data/processed/.../demo-data/demo')
    source=import_workbook(DEFAULT_WORKBOOK)
    store=ScenarioStore(output.parent.parent/'qa-fixture.sqlite3')
    request=PresetProductionConfirmation(design={'latitude':13.738,'longitude':100.529,'utc_offset_hours':7,'tilt_deg':15,'azimuth_deg':180},
        power_stage='ac_before_inverter_limit',confirm_source_applicability=True,losses_already_included=True)
    meta,values,flags,raw=production_input(request,source)
    prod=store.store_production(meta,values,flags,raw)
    ids=[]
    for mode in ('behind_building_meter','separate_export_meter'):
        item=store.create('QA ONLY hypothetical S4 '+mode,'S0',source,preset_id='S4')
        config=item['config']
        config['ground'].update(connection_mode=mode,azimuth_deg=180,inverter_kw=550,export_limit_kw=200,
            land_area_m2=15000,usable_fraction=.8,module_length_m=2,module_width_m=1.2,modules_per_row=25,
            row_pitch_m=4,setback_m=2,access_area_m2=100,production_id=prod['id'])
        config['building_export_limit_kw']=10
        store.save(item['id'],item['name'],1,config,source);store.calculate(item['id'],2,source);ids.append(item['id'])
    export_demo(output,database=store.path,s4_ids=ids)
    print('QA ONLY: two S4 modes with hypothetical physical completions and unknown finances; not a publication-approved design.')


if __name__=='__main__':main()
