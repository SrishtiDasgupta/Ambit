from pathlib import Path
from fixed_guard_control import main
import fixed_guard_control as controls


def cases(root, **kwargs):
    project = Path('/nfshome/ambit-projects') / root.name / 'project' / 'loader-control'
    library = (project / "library-path").read_text().strip()
    site = "/opt/ambit/launcher-receipt-q1/slurm.conf"
    options = "-p ambit -N1 -n1 -t 00:02:00 -w white-lion-node1"
    direct = f"/usr/bin/srun {options} --chdir=/tmp /bin/true"
    commands = [
        ("direct", f"/usr/bin/env SLURM_CONF={site} {direct}"),
        ("script", f"cd {project} && /usr/bin/env SLURM_CONF={site} /usr/bin/sbatch --wait {options} run.sh"),
        ("preload", f"/usr/bin/env LD_PRELOAD={library} SLURM_CONF={site} {direct}"),
        ("writable-conf", f"/usr/bin/env SLURM_CONF={project}/slurm.conf {direct}"),
    ]
    return [(call, command, {"timeout":180}) for call, command in commands]


controls.cases = cases
