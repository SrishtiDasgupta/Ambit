import shlex


def cases(window, root, calls, config):
    if window != 'composite_nested_shared_path':
        raise ValueError(window)
    commands = {
        'A':'sbatch workflow.sh',
        'B':'sbatch --wait -w white-lion-node1 prod.sh 1.0 && sh wait-file.sh nested-complete.ack',
        'C':'sbatch --wait -w white-lion-node2 analyse.sh',
    }
    return [(calls[k], 'set -eu; cd '+shlex.quote(str(root))+'; '+cmd, {'timeout':480})
            for k,cmd in commands.items()]
