"""Render the frozen round report with the job-tree Q1 rescore."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent.parent / 'readiness_round1'))
from rounds import report

def load(path):
    return json.loads(path.read_bytes())

def summarize():
    schedule = load(ROOT.parent.parent / 'readiness_round1/schedule.json')['slots']
    trials = []
    inputs = {}
    for flow in ('noaa', 'lammps', 'gr4j'):
        slot = f'h-v4-{flow}-01'
        base = ROOT.parent / 'storage' / slot
        packet = load(base / 'packet.json')
        rescore = load(ROOT / 'q1' / (flow + '.json'))
        if (rescore['trial'] != slot or rescore['archive_sha256'] != packet['archive_sha256']
                or rescore['capture_tag'] != packet['capture_tag']):
            raise ValueError(f'Score inputs differ for {slot}')
        original = [row for row in packet['units'] if row['question'] == 'Q1']
        def project(row):
            return {key:row[key] for key in ('question','unit','view','outcome')}
        if original != [project(row) for row in rescore['frozen']]:
            raise ValueError(f'Original Q1 units differ for {slot}')
        packet['units'] = [row for row in packet['units'] if row['question'] != 'Q1']
        packet['units'].extend(project(row) for row in rescore['rescored']['rows'])
        for path in (base / 'packet.json', ROOT / 'q1' / (flow + '.json')):
            inputs[str(path.relative_to(ROOT.parent))] = hashlib.sha256(path.read_bytes()).hexdigest()
        trials.append(packet)
    result = report(trials, schedule)
    result['input_sha256'] = inputs
    for trial in result['trials']:
        del trial['units']
    return result

if __name__ == '__main__':
    print(json.dumps(summarize(), indent=2))
