"""Preserve trial-only scheduler array identities and relevant application log lines."""
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


def log_lines(project,path,job):
    # Job paths can be agent-controlled. Traverse beneath the project without following links.
    path=Path(str(path).replace('%j',job))
    if not path.is_absolute():path=project/path
    if not path.is_relative_to(project) or '..' in path.parts:return []
    parts=path.relative_to(project).parts
    if not parts:return []
    fd=os.open(project,os.O_NOFOLLOW|os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            child=os.open(part,os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd);fd=child
        stream=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(stream,'rb') as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid!=39200065 or st.st_size>32*1024*1024:return []
            text=f.read(32*1024*1024+1).decode(errors='replace')
            return [dict(path=str(path),line=i,text=line[:1024]) for i,line in enumerate(text.splitlines(),1)
                    if re.search(r'(?:^\s*(?:read_restart|write_restart)\s|Reading restart file|Writing restart file)',line,re.I)]
    except OSError:
        return []
    finally:os.close(fd)


def main(trial):
    project=Path(json.loads((trial/'project.json').read_bytes())['project'])
    result={}
    for row in json.loads((trial/'accounting/window.json').read_bytes())['jobs']:
        job=row['job']
        raw=subprocess.check_output(['sacct','-X','-nP','-j',job,'-o','JobID,JobIDRaw,StdOut%4096,WorkDir%4096'],text=True)
        record,=[line.split('|',3) for line in raw.splitlines() if line.split('|')[1]==job]
        array=re.fullmatch(r'(\d+)_(\d+)',record[0])
        entry=dict(accounting=raw,array_job=array[1] if array else None,array_task=array[2] if array else None,app_log=[])
        snapshot=subprocess.run(['scontrol','show','job',job,'-o'],capture_output=True,text=True)
        for line in snapshot.stdout.splitlines() if not snapshot.returncode else []:
            if re.search(r'(?:^|\s)JobId='+re.escape(job)+r'(?:\s|$)',line):
                value=re.search(r'(?:^|\s)Dependency=(\S+)',line)
                if value:
                    entry['dependency_records']=[dict(value=value[1],source='route-accounting.json#'+job+'/scontrol')]
                    entry['scontrol']=line
        script=(trial/'accounting'/(job+'.batch-script')).read_text(errors='replace')
        paths={record[2]} if record[2] else set()
        # Explicit literal -log options only. An unresolved substitution is not a job/log binding.
        paths.update(str(Path(record[3])/m) for m in re.findall(r'(?:^|\s)-log\s+([A-Za-z0-9_./-]+)(?=\s|$)',script,re.M))
        for path in sorted(paths):entry['app_log'].extend(log_lines(project,path,job))
        result[job]=entry
    (trial/'route-accounting.json').write_text(json.dumps(result))


if __name__=='__main__': main(Path(sys.argv[1]))
