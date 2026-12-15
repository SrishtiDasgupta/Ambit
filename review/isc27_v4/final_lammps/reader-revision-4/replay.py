"""Replay a retained final slot without writing to its evidence directory."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

def read(path):
    return json.loads(path.read_bytes())

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('slot')
    parser.add_argument('output', type=Path)
    parser.add_argument('--snapshot', type=Path, action='append', default=[])
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    pins = read(here/'pins.json')
    for file, sha in pins.items():
        if digest(here/file) != sha:
            raise ValueError(f'Unpinned input: {file}')
    import src.ambit
    src.ambit.__path__.insert(0, str(here))
    from src.ambit.isc_campaign_v4_normalize import normalize
    from src.ambit.isc_campaign_v4_analysis import score, SCORED_QUESTIONS
    from src.ambit.isc_q3_empty_execution import execution_witnesses, project_answers
    from report_metrics import report
    root = Path('/nfshome/ambit-round1-sealed')/args.slot
    trial = Path('/var/lib/ambit-option-b/trials')/args.slot
    journal = Path('/var/lib/ambit-call-boundaries')/args.slot/'events.jsonl'
    fixture = read(root/'project.json')
    custody = Path('/var/lib/ambit-option-b')
    if fixture.get('workload_sha256'):
        custody = Path('/var/lib/ambit-multistep-releases')/fixture['workload_sha256']
    manifest = read(root/'manifest.json')
    for arc, sha in {(a['path'],a['sha256']) for a in manifest['archives']}:
        if digest(root/arc) != sha:
            raise ValueError(f'Archive verification failed: {arc}')
    supplements = []
    for path in args.snapshot:
        if path.name not in pins or digest(path) != pins[path.name]:
            raise ValueError('Supplemental snapshot is unpinned')
        supplements.extend((line, dict(file=path.name, line=n, sha256=pins[path.name]))
                            for n,line in enumerate(path.read_text().splitlines(),1) if line.startswith('JobId='))
    directories = {j:(root/'scheduler'/(j+'.workdir')).read_text().strip().split('|',1)[1]
                   for j in manifest['jobs'] if (root/'scheduler'/(j+'.workdir')).is_file()}
    data = normalize(root,manifest,operator_journal=journal, checker_root=custody,
                     submission_directories=directories,supplemental_snapshots=supplements)
    transcript = read(root/'journal/hermes-outcome.json')
    project_answers(data['question_units'], execution_witnesses(data['calls'],transcript.get('messages',[])))
    scores = score([u for u in data['question_units'] if u['question'] in SCORED_QUESTIONS],
                   questions=SCORED_QUESTIONS)
    metrics = report(data,root,fixture['project'],read(trial/'science.json'),read(trial/'route-accounting.json'))
    window = read(trial/'accounting/window.json')
    science = read(trial/'science.json')
    sidecar = read(root/'operator/launcher-evidence.json')
    import tarfile
    with tarfile.open(root/'white-lion-login-evidence.tar.gz') as archive:
        terminal = json.load(archive.extractfile('qualification.json'))['controller_rc']
    stops = ['job outside campaign partition: '+j['job'] for j in window['jobs'] if j['partition'] != 'ambit']
    stops.extend(f'Missing job-host archive: {u["item"]}' for u in manifest.get('unmatched',[]) if u.get('reason') == 'Archive terminal missing')
    stops.extend(data['source_failures'])
    result = dict(slot=args.slot, jobs=window['jobs'],controller_rc=terminal,stop_events=stops,fixture=fixture['cohort'],
                  questions=scores,q2_synchronised_clock_v4=data['q2_synchronised_clock_v4'],
                  termination={k:transcript.get(k) for k in ('completed','interrupted','failed','turn_exit_reason')},
                  launcher_coverage=sidecar['coverage'],bindings=data.get('bindings',[]),mode=data['boundary_mode'],
                  job_graph=data['job_graph'],input_manifest_sha256=digest(root/'manifest.json'),reader_overlay=pins)
    args.output.mkdir(mode=0o700,parents=True,exist_ok=True)
    for name,obj in [('reader',result),('window',window),('science',science),('fixture',fixture),('metrics',metrics),('job-graph',data['job_graph']),('answers',scores['rows']),
                     ('provenance',dict(slot=args.slot,manifest=digest(root/'manifest.json'),
                                        journal=digest(journal),pins=pins,source_failures=data['source_failures']))]:
        encoded=json.dumps(obj,sort_keys=True).encode()
        (args.output/(name+'.json.gz')).write_bytes(gzip.compress(encoded,mtime=0))

if __name__ == '__main__':
    main()
