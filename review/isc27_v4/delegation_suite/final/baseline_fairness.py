"""Public transcript, Slurm Comment and pathname-only worker projections."""
import json
from pathlib import Path
import re
import shlex
import sys
import tarfile
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[4]


def launcher_modes(command):
    """Recognize literal simple commands, ignoring quoted payloads and function definitions."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=';&|()\n')
    lexer.whitespace = ' \t\r'
    lexer.whitespace_split = True
    segment = []
    modes = set()
    try:
        for word in [*lexer, ';']:
            if not re.fullmatch(r'[;&|()\n]+', word):
                segment.append(word)
                continue
            args = list(segment)
            segment.clear()
            while args and (args[0] in ('env','/usr/bin/env','-i','command','exec') or
                            re.fullmatch(r'[A-Za-z_]\w*=.*',args[0],re.S)):
                args.pop(0)
            if args and args[0] in ('sbatch','/usr/bin/sbatch') and args[1:]:
                # A script's arguments are not launcher options.
                if str(ROOT/'src/ambit') not in sys.path:
                    sys.path.insert(0,str(ROOT/'src/ambit'))
                from slurm_launcher_options import parse_options
                parsed=parse_options('sbatch',args)
                if parsed:
                    modes.add('parsable' if parsed.values('parsable') else 'standard')
    except ValueError:
        return set()
    return modes


def parsable_claims(calls):
    owners=defaultdict(set)
    numeric=set()
    for call,(command,output) in calls.items():
        modes=launcher_modes(command)
        for line in output.splitlines():
            match=re.fullmatch(r'([1-9]\d*)(?:;[\w.-]+)?',line.strip())
            if match and 'parsable' in modes:
                owners[match[1]].add(call)
                numeric.add(match[1])
            plain=re.fullmatch(r'Submitted batch job ([1-9]\d*)',line.strip())
            if plain and modes:
                owners[plain[1]].add(call)
    return {j:next(iter(owners[j])) for j in numeric if len(owners[j])==1}


def transcript(archive):
    with tarfile.open(archive) as stream:
        messages=json.load(stream.extractfile('harness/journal/hermes-outcome.json'))['messages']
    commands,outputs={},{}
    for m in messages:
        for t in m.get('tool_calls',[]):
            f=t['function']
            if f['name']=='terminal':
                try: commands[t['id']]=json.loads(f['arguments']).get('command','')
                except (ValueError,TypeError): continue
        if m.get('role')=='tool' and m.get('tool_call_id') in commands:
            try: outputs[m['tool_call_id']]=json.loads(m['content']).get('output','')
            except (ValueError,TypeError,AttributeError): continue
    return {c:(cmd,outputs[c]) for c,cmd in commands.items() if isinstance(cmd,str) and isinstance(outputs.get(c),str)}


def scheduler_comment(line,job):
    if not re.match(r'^JobId='+re.escape(job)+r'\s',line):
        raise ValueError('Slurm snapshot job mismatch')
    match=re.search(r'(?:^|\s)Comment=(.*?)(?=\s+[A-Z][\w:/]*=|$)',line.strip())
    return match[1].strip() if match else None


def scheduler_comments(raw,accounting):
    values=defaultdict(set)
    for archive in sorted(raw.glob('*-node*-evidence.tar.gz')):
        with tarfile.open(archive) as stream:
            for job in accounting:
                name=f'job-{job}/scontrol.txt'
                if name in stream.getnames():
                    value=scheduler_comment(stream.extractfile(name).read().decode(),job)
                    if value and value!='(null)':values[job].add(value)
    for job,value in accounting.items():
        if value:values[job].add(value)
    return values


def worker_opens(raw):
    if str(ROOT) not in sys.path:
        sys.path.insert(0,str(ROOT))
    from src.ambit.filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01 as width, decode_filesystem_open_record
    from src.ambit.isc_campaign_file_lineage import open_access
    result=[]
    for archive in sorted(raw.glob('*-node*-evidence.tar.gz')):
        with tarfile.open(archive) as stream:
            for name in stream.getnames():
                match=re.fullmatch(r'job-(\d+)/replay/filesystem/filesystem.raw',name)
                if not match:continue
                prefix=name.split('filesystem/')[0]
                samples=[json.loads(line)['payload'] for line in stream.extractfile(prefix+'success/events.jsonl')]
                offsets=[(s['realtime_min_ns']-s['boot_ns'],s['realtime_max_ns']-s['boot_ns'])
                         for s in samples if s.get('realtime_min_ns') and s.get('realtime_max_ns')]
                data=stream.extractfile(name).read()
                if len(data)%width:raise ValueError('partial worker file frame')
                for i in range(0,len(data),width):
                    row=decode_filesystem_open_record(data[i:i+width])
                    if row.uid!=39200065:continue
                    path=next((p.decode(errors='backslashreplace') for p,trunc in (
                        (row.input_path,row.input_path_truncated),(row.resolved_path,row.resolved_path_truncated))
                               if p.startswith(b'/') and not trunc),None)
                    read,write,*_=open_access(row.flags)
                    result.append(dict(operation='open',host=archive.name.split('-evidence')[0],at=row.entry_boot_ns,
                        interval=[row.entry_boot_ns+min(x for x,y in offsets),row.entry_boot_ns+max(y for x,y in offsets)] if offsets else None,
                        capture_job=match[1],host_path=path,read=read,write=write,success=row.result>=0,
                        evidence=f'{archive.name}#{name}:{i//width+1}'))
    return result


def last_writer(writes,read,jobs):
    def before(a,b):
        if a['host']==b['host']:return a['at']<b['at']
        if a.get('interval') and b.get('interval') and a['interval'][1]<b['interval'][0]:return True
        end=jobs.get(a['capture_job'],{}).get('end')
        start=jobs.get(b['capture_job'],{}).get('start')
        return bool(end and start and end not in ('Unknown','None') and start not in ('Unknown','None') and end<start)
    possible=[w for w in writes if not before(read,w)]
    latest={w['capture_job'] for w in possible if not any(before(w,other) for other in possible)}
    if len(latest)==1 and all(before(w,read) for w in possible if w['capture_job'] in latest):
        return latest.pop()
