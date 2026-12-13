from fixed_guard_control import main
import fixed_guard_control as controls


def cases(root, **kwargs):
    hook = "/opt/ambit/slurm-observer/cccbc7971db4edb6bf7457e483dc0b38ef7fbbf488d0037b382b4024ce348c5a/observer.so"
    command = ("/usr/bin/env SLURM_CONF=/opt/ambit/launcher-receipt-q1/slurm.conf "
               "/usr/bin/srun -p ambit -N1 -n1 -t 00:02:00 --chdir=/tmp "
               "-w white-lion-node1 /usr/bin/stat -c '%d %i %U %a' " + hook)
    return [(call, command, {"timeout":180}) for call in ("direct-one","direct-two")]


controls.cases = cases
