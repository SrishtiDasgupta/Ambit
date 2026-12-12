"""Submit one natural-default walltime control through the activated variant partition."""
from pathlib import Path
import subprocess
import sys
project=Path(sys.argv[1])
project.mkdir(mode=0o700)
job=subprocess.check_output(['sbatch','--parsable','--partition=ambit','--chdir='+str(project),
                             '--nodelist=white-lion-node1','--wrap','touch variant-output'],text=True)
(project/'job.txt').write_text(job)
