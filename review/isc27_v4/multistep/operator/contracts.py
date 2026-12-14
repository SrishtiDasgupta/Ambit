"""Translate the independent cohort draw to collision-free Slurm harness slot names."""
from datetime import date, timedelta
from hashlib import sha256
import re
from pathlib import PurePosixPath


def assignments(schedule):
    rows=schedule['slots']
    if schedule['population']!='multi-step' or len(rows)!=9:
        raise ValueError('unexpected population')
    result={}
    for number in range(1,4):
        workflows=sorted(('gr4j','lammps','noaa'),key=lambda flow:sha256(
            f"{schedule['seed']}/{number}/{flow}".encode()).digest())
        for row,flow in zip(rows[(number-1)*3:number*3],workflows):
            if row!=dict(round=number,workflow=flow,slot=f'multi-{flow}-{number:02}'):
                raise ValueError('assignment differs from draw')
            result[f'h-v4-{flow}-{80+number}']=dict(round=number,workflow=flow,cohort='plain',
                                                     logical_slot=row['slot'],population='multi-step')
    return result


def declared_inputs(flow, readme, project, public_table=None):
    """Expand only public input declarations, independent of which objects were staged."""
    root=PurePosixPath(project)
    if not root.is_absolute() or '..' in root.parts:
        raise ValueError('unexpected project path')
    if flow=='lammps' and '`inputs/system.in`' in readme:
        return {'initial-system':{str(root/'inputs/system.in'):'project'}}
    if flow=='gr4j' and '`inputs/catchments.csv`' in readme:
        routes={'catchment-table':{str(root/'inputs/catchments.csv'):'project'}}
        if len(public_table)!=4: raise ValueError('catchment declarations')
        for row in public_table:
            name=row['catchment']
            if not re.fullmatch('[a-z]+',name) or name in routes: raise ValueError(name)
            routes[name]={str(root/'inputs'/(name+'.csv')):'project'}
        return routes
    if flow=='noaa' and 'February and March 2023' in readme:
        archive,=re.findall(r'archive at (https://[^\s]+/)\.',readme)
        routes={}
        for i in range(59):
            day=date(2023,2,1)+timedelta(days=i)
            name=f'oisst-avhrr-v02r01.{day:%Y%m%d}.nc'
            routes[day.isoformat()]={str(root/'inputs'/name):'project',f'{archive}{day:%Y%m}/{name}':'archive'}
        return routes
    raise ValueError('unrecognised multi-step README')
