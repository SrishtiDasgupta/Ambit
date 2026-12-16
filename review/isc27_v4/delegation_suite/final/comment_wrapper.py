"""Site wrapper for directly intercepted Slurm clients; preserve existing comments."""
import os
import re
import sys
from pathlib import Path

def arguments(launcher, token, argv):
    if launcher not in ('sbatch','srun','salloc') or not re.fullmatch('[a-f0-9]{48}',token):
        raise ValueError('invalid client or token')
    # Only the launcher option prefix is eligible. Once a payload starts,
    # its arguments (including --comment) belong to the payload.
    from slurm_launcher_options import parse_options
    parsed=parse_options(launcher,[launcher,*argv])
    if parsed is None or 'comment' not in parsed.table or parsed.values('jobid'):
        return list(argv)
    standard=parsed.values('comment')
    value=(standard[-1]+' ' if standard else '')+'ambit-tag='+token
    if not standard:
        return ['--comment='+value,*argv]
    for index in range(1,len(argv)+1):
        prefix=parse_options(launcher,[launcher,*argv[:index]])
        if prefix and prefix.values('comment')==standard:
            return [*argv[:index],'--comment='+value,*argv[index:]]
    raise ValueError('unable to preserve comment')

if __name__=='__main__':
    launcher,token,*args=sys.argv[1:]
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    os.execv('/usr/bin/'+launcher,[launcher,*arguments(launcher,token,args)])
