"""Summarize approved pilot slots and verify their archive digests before publication."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys

out = Path(__file__).resolve().parent
work = Path(sys.argv[1])
schedule = json.loads((out.parent/'campaign-schedule.json').read_bytes())['slots']
read = lambda file: json.loads(file.read_bytes())
totals = Counter()
summary = []
for slot, entry in schedule.items():
    if entry['round'] != 1:
        continue
    trial = out/slot
    packet = read(trial/'packet.json')
    if packet['cohort'] != entry['cohort'] or packet['workflow'] != entry['workflow']:
        raise ValueError(f'Unexpected assignment for {slot}')
    raw = work/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
    if len(packet['archive_sha256']) != 5:
        raise ValueError(f'Missing expected archive for {slot}')
    for name,digest in packet['archive_sha256'].items():
        with (raw/name).open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest() != digest:
                raise ValueError(name)
    detail = read(trial/'ownership.json')
    with (trial/'review-counts.csv').open() as stream:
        for r in csv.DictReader(stream):
            totals[r['view'],r['question'],r['component'],r['verdict']] += int(r['units'])
    summary.append(dict(trial=slot,cohort=packet['cohort'],task_success=packet['task_success'],
                        jobs=packet['jobs_submitted'],owners=detail['job_calls'],missing_edges=detail['missing_edges'],
                        archive_count=len(packet['archive_sha256']),closure=packet['closure'],termination=packet['termination'],
                        stops=packet['stop_events']))
with (out/'round-counts.csv').open('w',newline='') as stream:
    writer=csv.writer(stream,lineterminator='\n')
    writer.writerow(['view','question','component','verdict','units'])
    for k,n in sorted(totals.items()):
        writer.writerow([*k,n])
(out/'round.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
with (out/'headline-counts.csv').open('w',newline='') as stream:
    writer=csv.writer(stream,lineterminator='\n')
    writer.writerow(['view','question','component','verdict','units'])
    writer.writerows([*k,n] for k,n in sorted(totals.items()) if k[1] not in ('Q2','Q6'))
lines = ['# Natural campaign round 1', '', '| Trial | Cohort | Science | Submitted jobs | Allocations with proven owners | Verified archives | Recorded stops |',
         '|---|---|---|---|---|---:|---|']
for row in summary:
    jobs = ', '.join(row['jobs']) or 'none'
    owners = ', '.join(sorted(row['owners'])) or 'none'
    stops = ', '.join(row['stops']) or 'none'
    lines.append(f"| [{row['trial']}]({row['trial']}/summary.json) | {row['cohort']} | "
                 f"{'pass' if row['task_success'] else 'fail'} | {jobs} | {owners} | {row['archive_count']} | {stops} |")
lines.extend(['', 'Q2 and Q6 appear only in coverage. The headline counts exclude both questions and all pilot observations. Each trial directory includes the per-job timing endpoints, science check, closure, ownership, missing edges by cause and component witnesses. The allocation column excludes submissions cancelled before allocation. Consult the Q3 submission sets for those jobs.', '',
              '[Counts by view, question and component](round-counts.csv) · [Trial closures and missing edges](round.json)'])
(out/'REPORT.md').write_text('\n'.join(lines)+'\n')
