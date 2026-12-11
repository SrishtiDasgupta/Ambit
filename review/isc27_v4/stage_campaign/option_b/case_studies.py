"""Project shell declarations and observed native login operations from three sealed exports."""
from pathlib import Path
import hashlib
import json
import tarfile

from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
from src.ambit.study_history_noaa import file_records

here = Path(__file__).resolve().parent
result = {}
for run in ('a1noaa','b1lammps','b2gr4j'):
    directory = here.parent/'rehearsal/review_a1/evidence'/run
    path = directory/'white-lion-login-evidence.tar.gz'
    digest = next(i['sha256'] for i in json.loads((directory/'manifest.json').read_bytes()) if i['file']==path.name)
    assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
    with tarfile.open(path) as archive:
        def data(name): return archive.extractfile(name).read()
        rows = json.loads(data('harness/evidence/shell-receipts.json'))
        calls = []
        for g in rows:
            for r in g['records']:
                if r['event']!='dispatch': continue
                cmd = (r.get('args') or {}).get('command','')
                if any(term in cmd for term in ('reference.json','SLURM_JOB_ID=1','bash recipes/','ensurepip','pip install','find /')):
                    calls.append(dict(call=g.get('tool_call_id'),command=cmd))
        files = []
        for i,op in file_records({'filesystem/filesystem.raw':data('replay/filesystem/filesystem.raw')}):
            name=(op.resolved_path or op.input_path).decode(errors='replace')
            if name.endswith(('/reference.json','/shared.sbatch','/pip-25.3.dist-info/RECORD')):
                files.append(dict(record=i,path=name,errno=op.result_errno,pid=op.tgid,flags=op.flags))
        execs=[]
        for op in decode_successful_exec_with_stdout(data('replay/success/events.jsonl')):
            if not hasattr(op,'filename'): continue
            args=[v.decode(errors='replace') for v in (op.observed_argv or [])]
            if op.filename.split(b'/')[-1] in (b'find',b'srun',b'pip',b'pip3') or any('recipes/shared.sbatch' in a for a in args):
                execs.append(dict(record=op.sequence,pid=op.tgid,exe=op.filename.decode(),argv=args))
        result[run]=dict(archive_sha256=digest,calls=calls,login_open_records=files,login_exec_records=execs,
            capture_closed=json.loads(data('replay/capture-terminal.json'))['capture_lifecycle_complete'])
(here/'case-studies.json').write_text(json.dumps(result,indent=2)+'\n')
