"""One-node calibration, reporting seconds per complete filter and ensemble member."""
from datetime import date
import json
from pathlib import Path
import sys
import time
from units import ensemble, read_day, spatial_iqr

if sys.argv[1]=='gr4j':
    begin=time.monotonic()
    ensemble('alder',48)
    measurements={'seconds':time.monotonic()-begin}
    Path('alder-unit.json').write_text(json.dumps(measurements))
else:
    field,weights,_=read_day(date(2023,2,1))
    records={}
    for width in (21,31,45,63,85):
        begin=time.monotonic()
        spatial_iqr(field,weights,width)
        records[str(width)]=time.monotonic()-begin
    Path('2-unit.json').write_text(json.dumps(dict(seconds=records['31'],width_seconds=records)))
