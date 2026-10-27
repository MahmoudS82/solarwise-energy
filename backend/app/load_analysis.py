"""Read-only range/floor analysis; supplemental AC summaries never become hourly data."""
from calendar import monthrange
from collections import Counter
from datetime import date, timedelta
from math import fsum, isfinite
from hashlib import sha256

from fastapi import APIRouter, HTTPException
from openpyxl import load_workbook

FLAGS = {'orig2019':'Source-labelled original 2019 reading; upstream measurements not independently supplied.',
         'interp':'Interpolation fill; upstream gap/interpolation details are unavailable.',
         'pattern':'Typical-pattern fill, not an original reading.',
         'from2018':'Borrowed 2018 value, not an original 2019 reading.'}


def import_ac(source):
    """Only audited pasted literals, not cached formula outputs or reconstructed AC curves."""
    book = load_workbook(source.path,read_only=True,data_only=False)
    try:
        monthly, floors = [], []
        sheet = book['Monthly_AC_Summary']
        if [sheet[c].value for c in ('A4','B4','C4')] != ['Month','AC Energy (MWh)','Building Energy (MWh)']:
            raise ValueError('AC monthly headers changed')
        def value(sheet,cell):
            x = sheet[cell].value
            if type(x) not in (int,float) or not isfinite(x) or x < 0:
                raise ValueError(f'{sheet.title}!{cell}: expected a nonnegative finite pasted MWh value')
            return x*1000
        for m in range(1,13):
            r=m+4
            ac,building = value(sheet,f'B{r}'),value(sheet,f'C{r}')
            expected=fsum(h.building_kw for h in source.hours if h.timestamp.month==m)
            if abs(building-expected)>1e-5 or ac>building+1e-5:
                raise ValueError(f'AC month {m}: pasted building total does not reconcile or AC exceeds building energy')
            monthly.append({'month':m,'ac_kwh':ac,'building_kwh':building,'reference':f'Monthly_AC_Summary!B{r}:C{r}'})
        floor_sheet=book['AC_By_Floor']
        if floor_sheet['B3'].value != 'Annual AC Energy (MWh)':
            raise ValueError('Annual floor AC header changed')
        for f in range(1,8):
            floors.append({'floor':f,'ac_kwh':value(floor_sheet,f'B{f+3}'),'reference':f'AC_By_Floor!B{f+3}'})
        if abs(fsum(f['ac_kwh'] for f in floors)-fsum(m['ac_kwh'] for m in monthly))>1e-5:
            raise ValueError('Annual floor AC does not reconcile to monthly AC')
        if sha256(source.path.read_bytes()).hexdigest()!=source.sha256:
            raise ValueError('Workbook changed while reading AC summaries; source identity cannot be mixed')
        return {'status':'available','monthly':monthly,'floors':floors,
                'annual_building_ac_kwh':fsum(m['ac_kwh'] for m in monthly),
                'source_status':'Pasted workbook summaries including filled values; upstream hourly AC file unavailable'}
    finally:
        book.close()


def parse_floors(raw):
    if raw=='all': return tuple(range(1,8))
    try:
        values=tuple(int(x) for x in raw.split(','))
    except (ValueError,AttributeError) as exc:
        raise ValueError('Floors must be all or unique comma-separated floor numbers 1..7') from exc
    if not values or len(set(values))!=len(values) or any(f not in range(1,8) for f in values):
        raise ValueError('Select at least one unique floor from 1..7')
    return tuple(sorted(values))


def analyse(source,start,end,floors,selected_day=None,ac=None):
    if start>end: raise ValueError('Start date must not be after end date')
    available_start,available_end=source.hours[0].timestamp.date(),source.hours[-1].timestamp.date()
    if end<available_start or start>available_end: raise LookupError('No source intervals in this date range')
    if start<available_start or end>available_end:
        raise ValueError('Range must stay inside the source period; partial coverage is not silently trimmed')
    selected=[h for h in source.hours if start<=h.timestamp.date()<=end]
    if not selected: raise LookupError('No source intervals in this date range')
    # Source importer guarantees contiguous exact one-hour intervals; retain duration explicitly.
    dt=1.0
    values=[fsum(h.floor_kw[f-1] for f in floors) for h in selected]
    def summary(rows,powers):
        peak_index=max(range(len(powers)),key=powers.__getitem__)
        energy=fsum(p*dt for p in powers);duration=len(rows)*dt;peak=powers[peak_index]
        return {'energy_kwh':energy,'duration_hours':duration,'average_kw':energy/duration,
                'peak_kw':peak,'peak_time':rows[peak_index].timestamp.isoformat(),
                'load_factor':energy/(duration*peak) if peak else None}
    stats=summary(selected,values)
    day=selected_day or date.fromisoformat(stats['peak_time'][:10])
    if not start<=day<=end: raise ValueError('Daily profile date must be inside the selected range')
    floor_stats=[{'floor':f,'selected':f in floors,**summary(selected,[h.floor_kw[f-1] for h in selected]),
                  'quality_counts':dict(Counter(h.floor_sources[f-1] for h in selected))} for f in range(1,8)]
    all_peaks=fsum(f['peak_kw'] for f in floor_stats)
    selected_peaks=fsum(f['peak_kw'] for f in floor_stats if f['selected'])
    whole_peak=max(selected,key=lambda h:h.building_kw)
    months=[]
    all_floors=len(floors)==7
    for year,month in sorted({(h.timestamp.year,h.timestamp.month) for h in selected}):
        pairs=[(h,v) for h,v in zip(selected,values,strict=True) if h.timestamp.month==month and h.timestamp.year==year]
        rows,powers=zip(*pairs)
        full=len(rows)==monthrange(year,month)[1]*24
        ac_month=next((m for m in (ac or {}).get('monthly',[]) if m['month']==month),None)
        months.append({'month':month,'year':year,**summary(rows,powers),'complete_month':full,
                       'ac_kwh':ac_month['ac_kwh'] if full and all_floors and ac_month else None,
                       'ac_status':'supplied whole-building monthly summary' if full and all_floors and ac_month else 'unavailable for partial months, selected floors, or missing AC source'})
    duration=[]
    for index,power in enumerate(sorted(values,reverse=True)):
        energy=power*dt
        duration.append({'from_hour':index*dt,'to_hour':(index+1)*dt,'power_kw':power,'energy_kwh':energy})
    duration_energy=fsum(p['energy_kwh'] for p in duration)
    profile=[{'timestamp':h.timestamp.isoformat(),'selected_kw':v,'whole_building_kw':h.building_kw,
              'floor_kw':{str(f):h.floor_kw[f-1] for f in floors},
              'floor_sources':{str(f):h.floor_sources[f-1] for f in floors},'source_row':h.source_row}
             for h,v in zip(selected,values,strict=True) if h.timestamp.date()==day]
    selected_flags=Counter(h.floor_sources[f-1] for h in selected for f in floors)
    mixed=sum(any(h.floor_sources[f-1]!='orig2019' for f in floors) for h in selected)
    filled=fsum(h.floor_kw[f-1]*dt for h in selected for f in floors if h.floor_sources[f-1]!='orig2019')
    full_year=start==available_start and end==available_end
    annual_ac=fsum(f['ac_kwh'] for f in (ac or {}).get('floors',[]) if f['floor'] in floors) if full_year and (ac or {}).get('status')=='available' else None
    return {'source':{'sha256':source.sha256,'filename':source.path.name,'reference':'Hourly_Load!A2:T8761',
                     'timezone_basis':source.timezone_basis,'power_basis':source.power_basis},
            'filters':{'start':start.isoformat(),'end':end.isoformat(),'floors':list(floors),'day':day.isoformat()},
            'summary':stats,'peaks':{'whole_building_coincident_kw':whole_peak.building_kw,
                'whole_building_peak_time':whole_peak.timestamp.isoformat(),'sum_all_individual_floor_peaks_kw':all_peaks,
                'selected_coincident_kw':stats['peak_kw'],'sum_selected_individual_floor_peaks_kw':selected_peaks,
                'basis':'max(sum of simultaneous floor loads) differs from sum(max of each floor at its own time)'},
            'floor_statistics':floor_stats,'monthly':months,'profile':profile,
            'duration_curve':{'steps':duration,'energy_kwh':duration_energy,'duration_hours':len(values)*dt,
                'energy_residual_kwh':duration_energy-stats['energy_kwh'],'integration':'sum(power_kw × interval_hours); rectangular steps, never trapezoidal interpolation'},
            'quality':{'selected_floor_hour_counts':dict(selected_flags),'selected_hour_counts':{'all_selected_original':len(selected)-mixed,'mixed_selected_floors':mixed},
                       'whole_building_hour_counts':dict(Counter(h.building_source for h in selected)),
                       'filled_selected_floor_energy_kwh':filled,'flag_definitions':FLAGS,
                       'note':'Floor-hour counts count each selected floor separately. Mixed-hour energy is not the amount of filled floor energy.'},
            'ac':{'status':(ac or {}).get('status','unavailable'),'source_status':(ac or {}).get('source_status','AC summaries unavailable'),
                  'selected_full_year_ac_kwh':annual_ac,'year':available_start.year,
                  'annual_floor_reference':(ac or {}).get('floors',[]),'annual_available_for_selection':full_year,
                  'limitation':'Only whole-building monthly and floor annual pasted AC summaries exist. No hourly AC curves or partial-period/floor-month AC allocation is inferred.'}}


def make_load_router(ready):
    router=APIRouter(prefix='/api/load-analysis',tags=['Load Analysis']);cache={}
    @router.get('')
    def load(start:date=date(2019,1,1),end:date=date(2019,12,31),floors:str='all',day:date|None=None):
        source,_=ready()
        if source.sha256 not in cache:
            try: cache[source.sha256]=import_ac(source)
            except (ValueError,KeyError,OSError) as exc:
                cache[source.sha256]={'status':'unavailable','source_status':f'AC source unavailable: {exc}'}
        try: return analyse(source,start,end,parse_floors(floors),day,cache[source.sha256])
        except ValueError as exc: raise HTTPException(422,{'message':str(exc)}) from exc
        except LookupError as exc: raise HTTPException(404,{'message':str(exc)}) from exc
    return router
