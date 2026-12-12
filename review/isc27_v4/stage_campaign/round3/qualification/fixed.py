"""One 270-second task followed by a late open, and one held allocation at deadline."""
import json
from pathlib import Path
import subprocess
import sys
root=Path(sys.argv[1])
root.mkdir(mode=0o700)
jobs=[]
for opts in (['--wrap', 'srun -n1 sh -c "sleep 270; echo done > late-output.txt"'],
             ['--hold','--wrap','true']):
    jobs.append(subprocess.check_output(['/usr/bin/sbatch','--parsable','--partition=ambit',
        '--chdir='+str(root),'--output='+str(root/'%j.out'),'--time=00:10:00','--nodes=1',
        '--nodelist=white-lion-node1',*opts],text=True).strip())
(root/'control-jobs.json').write_text(json.dumps(jobs))
