"""Non-interactive Option B controller in a private, root-provisioned runtime."""
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys
from unittest.mock import patch

from src.ambit.isc_campaign_shell_agent import run


def trusted(path: Path) -> None:
    for component in (path, *path.parents):
        mode = component.lstat()
        if mode.st_uid != 0 or mode.st_mode & 0o022 or stat.S_ISLNK(mode.st_mode):
            raise PermissionError(f'Untrusted operator path {component}')


def main(root: Path, provider_fd: int) -> None:
    from placement import placement
    placement()
    from tools.environments import local
    from tools import process_registry
    root = root.absolute()
    for name in ('policy.json','launch.json','runtime.json','terminal-shell','public-slot','plugin'):
        trusted(root/name)
    launch = root/'launch.json'
    plan = json.loads(launch.read_bytes())
    policy = json.loads((root/'policy.json').read_bytes())
    if plan['task'] != Path(__file__).with_name('prompt.txt').read_text().strip():
        raise ValueError('Unexpected public task prompt')
    if plan['cohort'] != 'option-b':
        raise ValueError('Expected an Option B release')
    for name in ('readable_namespace_inventory','worker_namespace_inventory','login_cgroup','software_modules',
                 'root_only_scorer','runtime_isolation'):
        if policy['checks'][name]['verified'] is not True or not policy['checks'][name]['evidence']:
            raise ValueError(f'Missing site qualification: {name}')
    work = Path(policy['project'])
    runtime = json.loads((root/'runtime.json').read_bytes())
    trusted(Path(runtime['executable']).resolve())
    shell = str(root/'terminal-shell')
    public = Path('/nfshome/ambit-projects')/(root/'public-slot').read_text().strip()
    if work != public/'project' or not (public/'shell-state').is_dir():
        raise ValueError('Public workspace and terminal namespace differ')
    # Both pipe and PTY background spawns use _find_shell. Foreground and
    # adopted foreground processes come from LocalEnvironment._run_bash.
    with ExitStack() as stack:
        stack.enter_context(patch.object(local.LocalEnvironment,'get_temp_dir',return_value=str(public/'shell-state')))
        stack.enter_context(patch.object(local,'_find_bash',return_value=shell))
        stack.enter_context(patch.object(process_registry,'_find_shell',return_value=shell))
        run(work,Path(policy['private_journal']),root/'policy.json',launch,
            sha256(launch.read_bytes()).hexdigest(),plan['task'],runtime,root/'plugin',
            provider_fd=provider_fd,assignment=plan['workflow'])


if __name__ == '__main__':
    main(Path(sys.argv[1]), int(sys.argv[2]))
