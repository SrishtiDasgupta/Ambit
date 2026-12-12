"""Bind one campaign controller to the saved slot, site qualification and retained project."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
CAMPAIGN = HERE.parents[1]
REPO = HERE.parents[4]


def prepare(slot: str, tag: str, storage: Path) -> None:
    if not re.fullmatch(r'f23[a-z0-9]+', tag):
        raise ValueError('Invalid capture tag')
    schedule = json.loads((HERE.parent/'schedule.json').read_bytes())['slots']
    from gates import assignment
    entry, previous = assignment(json.loads((HERE.parent/'schedule.json').read_bytes()), slot)
    flow = entry['workflow']
    out = REPO/'temp'/('isc-campaign-shell-'+tag)
    def digest(path):
        return sha256(path.read_bytes()).hexdigest()
    files = {
        'no_sudo': CAMPAIGN/'rehearsal/access.log',
        'proxy_only_egress': CAMPAIGN/'rehearsal/access.log',
        'limited_slurm_partition': CAMPAIGN/'rehearsal/placement.log',
        'slurm_walltime': CAMPAIGN/'rehearsal/placement.log',
        'shared_storage_reserve': storage,
        'readable_namespace_inventory': CAMPAIGN/'same_user_check/permissions.log',
        'worker_namespace_inventory': CAMPAIGN/'same_user_check/permissions.log',
        'login_cgroup': CAMPAIGN/'same_user_check/check.log',
        'software_modules': CAMPAIGN/'option_b/verification/modules.log',
        'root_only_scorer': CAMPAIGN/'option_b/verification/site.log',
        'runtime_isolation': CAMPAIGN/'provider_proxy/live.log',
    }
    for path in files.values():
        log = path.read_text()
        if 'failed=0' not in log or 'fatal:' in log:
            raise ValueError(f'Failed qualification: {path}')
    def save(name, value):
        (out/name).write_text(json.dumps(value, sort_keys=True))
    project = '/nfshome/ambit-projects/'+slot+'/project'
    policy = dict(shell_uid=39200065,operator_uid=0,project=project,
                  private_journal='/nfshome/user_srishti/'+out.name,
                  checks={name:dict(verified=True,evidence=digest(path)) for name,path in files.items()})
    save('policy.json', policy)
    prompt = (CAMPAIGN/'option_b/prompt.txt').read_bytes()
    task = prompt.decode().strip()
    (out/'prompt.txt').write_bytes(prompt)
    # The capture supervisor uses this flag to select the receipt-enabled Slurm client.
    # Record the independently pinned offline policy alongside it.
    reader = json.loads((HERE/'reader-package.json').read_bytes())
    save('launch.json',dict(launch_authorized=True,cohort='option-b',slot=slot,launcher_binding_policy='observed-uid-v2',
                           reader_policy=reader['ownership_policy'],reader_source=reader['source_revision'],task=task,
                           workflow=flow,partition_minutes=(4 if flow=='lammps' and schedule[slot]['cohort']=='variant' else 20),site_policy_sha256=digest(out/'policy.json'),
                           task_sha256={flow:sha256(task.encode()).hexdigest()}))
    runtime = json.loads((CAMPAIGN.parent/'stage_h/hermes_login_burst/hermes.json').read_bytes())['runtime']
    runtime['executable']='/nfshome/ambit-site-runtime/hermes/source/.venv/bin/python'
    save('runtime.json', runtime)
    (out/'public-slot').write_text(slot+'\n')
    retained = os.environ.get('AMBIT_FROZEN_CONTROLLER_BUNDLE')
    frozen = Path(retained) if retained else CAMPAIGN/'round4/controls.pyz'
    if frozen.is_file() or retained:
        package = frozen.read_bytes()
        pin = json.loads((CAMPAIGN/'round1/handoff/profile.json').read_bytes())['controller_bundle_sha256']
        if sha256(package).hexdigest() != pin:
            raise ValueError('Retained controller differs from the frozen package')
        with (out/'controls.pyz').open('xb') as stream:
            stream.write(package)
    else:
        raise FileNotFoundError(frozen)


if __name__ == '__main__':
    prepare(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
