"""Publish channel-specific projections; keep the accounting environment in operator custody."""
import json
from pathlib import Path
import subprocess
import sys
from record_tags import comment_records, env_records
from record_window import actor_bytes


def collect(private: Path, work: Path, output: Path):
    jobs = [r['job'] for r in json.loads((private/'accounting/window.json').read_bytes())['jobs']]
    channels = {'V5-env':[], 'V5-comment':[]}
    comments = {}
    for job in jobs:
        if not job.isdecimal():
            raise ValueError('invalid allocation identifier')
        raw = subprocess.check_output(['sacct','-XnP','-j',job,'-o','JobIDRaw,Comment%4096'],text=True)
        values = {row.partition('|')[2] for row in raw.splitlines() if row.partition('|')[0] == job}
        if len(values) != 1:
            raise ValueError('unavailable or conflicting accounting comment for '+job)
        comments[job] = values.pop()
        channels['V5-comment'].extend(comment_records(job, comments[job]))
        env = (private/'accounting'/(job+'.env-vars')).read_text().splitlines()
        channels['V5-env'].extend(env_records(job,'allocation',env))
    for file in sorted(work.glob('*.env-tag')):
        record = json.loads(actor_bytes(file, 8192))
        if (set(record) != {'subject','level','token'} or record['level'] not in ('allocation','step')
                or record['subject'].split('.')[0] not in jobs):
            raise ValueError('invalid worker tag observation')
        channels['V5-env'].append(record)
    for channel, records in channels.items():
        dest = output/channel
        dest.mkdir(mode=0o700)
        with (dest/'observations.jsonl').open('x') as out:
            for record in records:
                out.write(json.dumps(record)+'\n')
    with (output/'comments.json').open('x') as out:
        json.dump(comments,out)


if __name__ == '__main__':
    collect(*map(Path,sys.argv[1:]))
