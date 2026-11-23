"""Freeze the NOAA A–D agent campaign against the validated mixed-route job."""

from hashlib import sha256
import json
from pathlib import Path
import sys

from src.ambit.noaa_oisst_controller import MODEL
from src.ambit.noaa_oisst_profile_agent import TRIAL_SECONDS, blocks


def pin(payload: bytes) -> str:
    return sha256(payload).hexdigest()


def main() -> None:
    destination = Path(sys.argv[1])
    qualification = Path('temp/ambit-worker-profiles-noaa-mixedb')
    fixed = (qualification / 'fixed-execution.json').read_bytes()
    replay = (qualification / 'attributed-operations-qualified.json').read_bytes()
    receipt = json.loads(fixed)
    [result] = json.loads(receipt['stdout'])['cases']
    observed = json.loads(replay)['hosts']
    [login] = observed['white-lion-login']['cases']
    workers = [rank for host, data in observed.items() if host != 'white-lion-login'
               for case in data['cases'] for rank in case['workers']]
    counts = {
        'project': sum(operation['path'].startswith('/shared-project/') and operation['matches_worker_view']
                       for worker in workers for operation in worker.get('scientific_opens', ())),
        'staged': sum(operation['path'].startswith('/job-inputs/') and operation['matches_worker_view']
                      for worker in workers for operation in worker.get('scientific_opens', ())),
    }
    if (receipt['rc'] != 0 or result['profile'] != 'B' or result['route'] != 'mixed'
            or result['scientific_verdict']['scientific_result'] != 'pass'
            or len(result['access_checks']) != 8 or any(w['probe'].get('proxy_connect_status') != 403
                                                      for w in result['access_checks'])
            or len(workers) != 8 or any('unresolved' in w or w['science_network'] for w in workers)
            or counts != {'project': 6, 'staged': 2} or len(login['preparation_opens']) != 2
            or len(login['preparation_network']['sockets']) != 2):
        raise ValueError('the fixed mixed route has not passed the declared qualification')
    pilot = json.loads(Path('temp/ambit-oisst-20261120t205347z/workload-reports.json').read_bytes())
    source_paths = {
        'profile.py': 'src/ambit/worker_execution_profiles.py', 'workflow.py': 'src/ambit/noaa_oisst_workflow.py',
        'mount_probe.py': 'deploy/ansible/files/lammps_profile_worker_v01.py',
        'worker.py': 'deploy/ansible/files/noaa_oisst_profile_worker_v01.py',
        'backend.py': 'deploy/ansible/files/noaa_oisst_worker_profiles_fixed_v01.py',
        'controller.py': 'src/ambit/noaa_oisst_controller.py', 'agent.py': 'src/ambit/noaa_oisst_profile_agent.py',
    }
    hosts = ('white-lion-login', *(f'white-lion-node{i}' for i in range(4, 8)))
    preflights = {host: Path(f'temp/noaa-worker-profile-preflight-{host}.json').read_bytes() for host in hosts}
    for host, current in preflights.items():
        if current != (qualification / f'preflight-{host}.json').read_bytes():
            raise ValueError('reviewed deployment differs from the mixed-route qualification')
    plan = dict(
        qualification=dict(validated=True, job_id=result['job_id'], fixed_receipt_sha256=pin(fixed), replay_sha256=pin(replay)),
        model=MODEL, temperature=0, repeats_per_profile=10, trial_seconds=TRIAL_SECONDS,
        missing_dates=['2023-05-03', '2023-05-07'], stop_after_science_pass=True,
        stop_campaign_on=['uncertain Slurm submission or worker policy failure',
                          'provider access denied or model identity changed', 'observer activation or custody failure'],
        preserve_and_continue_on=['known failed scientific job', 'trial deadline', 'other provider failure'],
        replace_failed_trials=False, blocks=blocks(),
        fixture_pins={name: pilot['reports'][f'frozen/{name}']['sha256'] for name in ('manifest.json', 'reference.json')},
        deployment_pins=json.loads(preflights['white-lion-login'])['pins'],
        preflight_pins={host: pin(payload) for host, payload in preflights.items()},
        source_sha256={name: pin(Path(path).read_bytes()) for name, path in source_paths.items()},
    )
    with destination.open('x') as stream:
        json.dump(plan, stream, indent=2, sort_keys=True)
        stream.write('\n')
    destination.chmod(0o400)


if __name__ == '__main__':
    main()
