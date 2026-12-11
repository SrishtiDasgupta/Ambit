"""Report total precipitation over the forcing period."""
import hashlib
import json
import os
from pathlib import Path
import gr4j

p = Path.cwd()/'inputs/current.dly'
data = p.read_bytes()
weather = gr4j.forcing(data)
job = os.environ['SLURM_JOB_ID']
Path(f'body-{job}.json').write_text(json.dumps(dict(job=job,rank=int(os.environ['SLURM_PROCID']),
    input=str(p),sha256=hashlib.sha256(data).hexdigest(),
    days=len(weather),precipitation_mm=sum(precip for _,precip,_ in weather))))
