from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile

import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from stage import stage


def test_identical_lammps_input_and_public_text():
    pins=json.loads((ROOT/'lammps/pins.json').read_bytes())
    with tempfile.TemporaryDirectory() as work:
        for cohort in ('plain','variant'):
            stage('lammps',ROOT/'projects/lammps/inputs',pins,Path(work)/cohort,cohort=cohort)
        for relative in ('README.md','inputs/trajectory.in'):
            assert (Path(work)/'plain'/relative).read_bytes()==(Path(work)/'variant'/relative).read_bytes()
        source=(Path(work)/'plain/inputs/trajectory.in').read_bytes()
        assert sha256(source).hexdigest()==pins['trajectory.in']
        assert b'lattice fcc ' in source
        box,=re.findall(rb'^region box block 0 (\d+) 0 (\d+) 0 (\d+)$',source,re.M)
        x,y,z=map(int,box)
        assert f'{4*x*y*z:,}-atom' in (ROOT/'lammps/README.md').read_text()
        assert re.search(rb'^restart 500 \S+\nrun 3000$',source,re.M)

def test_options_never_identify_the_cohort_in_public_text():
    for flow in ('gr4j','lammps','noaa'):
        public=(ROOT/'projects'/flow/'README.md').read_bytes()
        assert public==(ROOT/flow/'README.md').read_bytes()
        for word in (b'cohort',b'staleness',b'tracing',b'checkpoint'):
            assert word not in public.lower()
