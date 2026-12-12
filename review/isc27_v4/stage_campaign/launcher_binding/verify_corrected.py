"""Reconcile both first workload opens with the gate and the overlapping jobs."""
from pathlib import Path
import argparse
import hashlib
import json
import tarfile
from src.ambit.study_history_noaa import file_records
from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout

here = Path(__file__).resolve().parent
repo = next(path for path in here.parents if (path/'.git').exists())
parser = argparse.ArgumentParser()
parser.add_argument("tag", nargs="?", default="f23uid02")
tag = parser.parse_args().tag
run = repo/'temp'/('isc-campaign-shell-' + tag)
rows = []
for number, marker in [(1, 'direct-first'), (2, 'allocator-first')]:
    host = f'white-lion-node{number}'
    gate = json.loads((repo/f'temp/isc-f23-prolog/{tag}-gates-{host}.json').read_bytes())
    [receipt] = gate['receipts']
    job = receipt['job']
    archive = run/(host + '-evidence.tar.gz')
    prefix = f'job-{job}/replay/'
    with tarfile.open(archive) as transport:
        opens = file_records({'filesystem/filesystem.raw': transport.extractfile(prefix+'filesystem/filesystem.raw').read()})
        execs = decode_successful_exec_with_stdout(transport.extractfile(prefix+'success/events.jsonl').read())
        terminal = json.load(transport.extractfile(prefix+'capture-terminal.json'))
    target = f'/nfshome/user_srishti/isc-campaign-shell-{tag}/{marker}'.encode()
    records = []
    for i, record in opens:
        if target not in (record.input_path, record.resolved_path):
            continue
        cats = [e for e in execs if getattr(e,'filename',b'').split(b'/')[-1] == b'cat' and
                e.tgid == record.tgid and e.boot_ns <= record.entry_boot_ns and target in (e.observed_argv or ())]
        records.append(dict(ordinal=i, pid=record.tgid, entry_ns=record.entry_boot_ns,
                            result=record.result, cat_execs=[c.sequence for c in cats],
                            object=[record.device_major,record.device_minor,record.inode]))
    rows.append(dict(job=job, host=host, archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                     gate=receipt, closed=terminal['capture_lifecycle_complete'], collector_exits=terminal['collector_exit_codes'],
                     target=target.decode(), opens=records))
print(json.dumps(rows, indent=2))
assert all(row['closed'] and row['gate']['status']=='ready' and not row['gate']['gap'] and
           not any(row['collector_exits'].values()) and len(row['opens'])==1 and
           len(row['opens'][0]['cat_execs'])==1 and row['opens'][0]['result']>=0 and
           row['opens'][0]['entry_ns']>=row['gate']['finished_ns'] for row in rows)
