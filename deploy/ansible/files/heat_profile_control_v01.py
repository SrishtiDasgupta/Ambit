"""Short rank-side open control for the filesystem attribution release."""

from hashlib import sha256
import json
import os
from pathlib import Path
import sys


path = Path(sys.argv[1])
if path != Path('/job-inputs/seed.petsc'):
    raise ValueError('unexpected probe input location')
raw = path.read_bytes()
rank = int(os.environ['SLURM_PROCID'])
with Path(f'/work/control-{rank}.json').open('x') as stream:
    json.dump(dict(rank=rank, path=str(path), bytes=len(raw), sha256=sha256(raw).hexdigest()), stream)
