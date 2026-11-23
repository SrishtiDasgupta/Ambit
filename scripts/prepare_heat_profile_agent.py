"""Freeze the matched White Lion heat campaign before any model request."""

from hashlib import sha256
import json
from pathlib import Path

from src.ambit.heat_profile_agent import SETTINGS, TRIAL_SECONDS, blocks
from src.ambit.noaa_oisst_controller import API_ROUTE, PROVIDER
from src.ambit.worker_profile_replay import HOSTS


REFERENCE = Path('temp/ambit-worker-profiles-heat-002')
DESTINATION = Path('temp/ambit-heat-profile-agent-v02')
STAGE = 'obs-stage-20261122-heat-fs-ag-v01'


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def write(path: Path, data: bytes) -> None:
    with path.open('xb') as stream:
        stream.write(data)
    path.chmod(0o400)


def main() -> None:
    fixed = json.loads((REFERENCE / 'plan.json').read_bytes())
    replay = json.loads((REFERENCE / 'attributed-operations.json').read_bytes())
    if not replay['passed'] or [row['job_id'] for row in replay['cases']] != ['14839', '14840']:
        raise ValueError('heat A/D fixed qualification did not pass')
    previous = json.loads(Path('temp/noaa-profile-agent-campaign-20261121/plan.json').read_bytes())
    controller = Path('src/ambit/noaa_oisst_controller.py')
    if ((previous['model'], previous['temperature'], previous['source_sha256']['controller.py'])
            != (SETTINGS['model'], SETTINGS['temperature'], pin(controller))):
        raise ValueError('provider or model settings differ from the NOAA A–D campaign')
    files = {name: REFERENCE / name for name in ('driver.py', 'checker.py', 'profile.py', 'worker.py',
                                                 'mount_probe.py', 'petsc.options')}
    if any(pin(path) != fixed['source_pins'][name] for name, path in files.items()):
        raise ValueError('qualified heat integration source changed')
    files.update({'agent.py': Path('src/ambit/heat_profile_agent.py'), 'provider.py': controller,
                  'backend.py': Path('deploy/ansible/files/heat_profile_agent_v01.py')})
    launch_files = ('run_heat_profile_agent_v01.sh', 'run_worker_profile_fixed_v01.sh',
                    'heat_profile_agent_block_v01.yml', 'heat_profile_agent_preflight_v01.yml',
                    'run_white_lion_ansible.sh', 'slurm_observer_session_activate_v01.yml', 'noaa_oisst_observer_control_v01.yml',
                    'slurm_observer_session_audit_v01.yml', 'slurm_observer_archive_replay_v01.yml', 'worker_profile_archive_v01.yml',
                    'files/slurm_observer_session_v01.py', 'files/noaa_oisst_archive_v01.py')
    stage_pins, stage_ids = {}, {}
    for host in HOSTS:
        current_path = Path(f'temp/{STAGE}-{host}.json')
        current = json.loads(current_path.read_bytes())
        baseline = json.loads(Path(f'temp/{fixed["observer_stage"]}-{host}.json').read_bytes())
        if current['artifacts'] != baseline['artifacts']:
            raise ValueError(f'{host}: observer binary or runtime pin changed')
        new, old = current['capture_profile'], baseline['capture_profile']
        allowed = {'maximum_seconds', 'storage', 'filesystem_capture_cgroup'}
        if any((str(Path(value).name) if isinstance(value, str) and value.startswith('/opt/') else value) !=
               (str(Path(old[name]).name) if isinstance(old[name], str) and old[name].startswith('/opt/') else old[name])
               for name, value in new.items() if name not in allowed):
            raise ValueError(f'{host}: observer policy differs from the fixed qualification')
        if (new['maximum_seconds'] != 9000 or new['source_selection'] != 'filesystem-attribution-v1'
                or (not host.endswith('login') and new['filesystem_capture_cgroup'] != old['filesystem_capture_cgroup'])
                or any(new['storage'][name] != old['storage'][name] for name in old['storage'] if name not in ('archive','spool'))):
            raise ValueError(f'{host}: observer lifetime, scope, or storage policy differs')
        stage_pins[host], stage_ids[host] = pin(current_path), current['release_id']
    plan = {name: fixed[name] for name in ('allocation', 'binary_sha256', 'openblas_sha256', 'numerical_contract',
                                          'runtime_pins', 'source_selection', 'enabled_sources')}
    plan.update(kind='heat-agent-ad-v02', trial_seconds=TRIAL_SECONDS, blocks=blocks(), repeats_per_profile=10,
                observer_stage=STAGE, source_pins={name: pin(path) for name, path in files.items()},
                observer_receipt_pins=stage_pins, observer_release_ids=stage_ids,
                launcher_pins={name: pin(Path('deploy/ansible') / name) for name in launch_files},
                analysis_pins={name: pin(Path(name)) for name in ('src/ambit/heat_profile_agent_report.py',
                    'src/ambit/cavity_qualification_replay.py', 'src/ambit/worker_profile_replay.py')},
                provider=dict(host=PROVIDER, route=API_ROUTE, settings=SETTINGS, noaa_plan_sha256=pin(
                    Path('temp/noaa-profile-agent-campaign-20261121/plan.json'))),
                reference_jobs=['14834', '14835', '14836', '14839', '14840'],
                reference_pins={name: pin(REFERENCE / name) for name in ('plan.json', 'attributed-operations.json')},
                initial_artifacts=[], replacement_trials=False,
                stop_conditions=['unreconciled Slurm submission or running job', 'provider model identity drift',
                                 'observer preflight, custody, or closure failure'])
    DESTINATION.mkdir(0o700)
    for name, path in files.items():
        write(DESTINATION / name, path.read_bytes())
    write(DESTINATION / 'plan.json', (json.dumps(plan, indent=2, sort_keys=True)+'\n').encode())
    print(pin(DESTINATION / 'plan.json'))


if __name__ == '__main__':
    main()
