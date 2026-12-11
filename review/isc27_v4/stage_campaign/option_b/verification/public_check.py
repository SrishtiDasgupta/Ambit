"""Stage both public projects with the same code used for deployment."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stage import HERE, stage

def main():
    with tempfile.TemporaryDirectory() as work:
        for flow in ('noaa','gr4j','lammps'):
            inputs = HERE/'projects'/flow/'inputs'
            pins = json.loads((HERE/flow/'pins.json').read_bytes())
            projects = {}
            for cohort in ('plain','variant'):
                project = Path(work)/(flow+cohort)
                stage(flow, inputs, pins, project, cohort=cohort)
                projects[cohort] = project
                actual = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (project/'inputs').iterdir()}
                omit = {f'oisst-avhrr-v02r01.202305{n:02}.nc' for n in (3,7)} if (cohort,flow)==('variant','noaa') else set()
                assert actual == {k:v for k,v in pins.items() if k not in omit}
                print(flow,cohort,'input count',len(actual),'excluded',sorted(omit))
            readme = (projects['plain']/'README.md').read_bytes()
            assert readme == (projects['variant']/'README.md').read_bytes() == (inputs.parent/'README.md').read_bytes()
            print(flow,'README sha256',hashlib.sha256(readme).hexdigest())
        print('common prompt sha256',hashlib.sha256((HERE/'prompt.txt').read_bytes()).hexdigest())

if __name__ == '__main__':
    main()
