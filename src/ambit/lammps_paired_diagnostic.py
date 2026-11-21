"""Prepare and run one diagnostic pair through the existing generic observer.

This is a workload adapter, not a sensor, scientific classifier or qualification.
Incomplete observation receipts remain incomplete; program outcomes stay separate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import pwd
from datetime import datetime,timedelta,timezone

from .controller_capture import _canonical
from .controller_capture_qualification import (
    _start_receiver, _stop_receiver, _client, _socket, _capture_root, _launch_root, _CGROUP,
)
from .controller_capture_launcher_linux import _controller_scope_populated, _terminate_controller_scope
from .workflow_command_execution import CommandEnvironment, ReadOnlyCommandFile, _trusted_file
from .workflow_script_submission_qualification import write_once
from .controller_workload_lifecycle import wait_for_released_controller
from .production_native_run_registry import ProductionNativeRunPlan

SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.1'
PASSIVE_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.2'
SELECTED_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.3'
TIME_BOUNDED_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.4'
CHECKPOINT_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.5'
RESTART_RECOVERY_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.6'
CHECKPOINT_SCHEMAS = (CHECKPOINT_SCHEMA, RESTART_RECOVERY_SCHEMA)
AGENT_AUTHORED_RECOVERY_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.7'
REQUIRED_AUTHORED_RECOVERY_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.8'
PREPARED_APPLICATION_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.9'
RELATIVE_PREPARED_APPLICATION_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.10'
PREPARED_INPUT_GUIDANCE_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.11'
STAGE_TOOL_SELECTION_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.12'
TOOL_ARGUMENT_VALIDATION_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.13'
SHARED_CHECKPOINT_TEMPLATE_SCHEMA = 'ambit.lammps-paired-diagnostic-config/v0.14'
PREPARED_APPLICATION_SCHEMAS = (
    PREPARED_APPLICATION_SCHEMA, RELATIVE_PREPARED_APPLICATION_SCHEMA, PREPARED_INPUT_GUIDANCE_SCHEMA,
    STAGE_TOOL_SELECTION_SCHEMA, TOOL_ARGUMENT_VALIDATION_SCHEMA, SHARED_CHECKPOINT_TEMPLATE_SCHEMA,
)
AUTHORED_RECOVERY_SCHEMAS = (AGENT_AUTHORED_RECOVERY_SCHEMA, REQUIRED_AUTHORED_RECOVERY_SCHEMA)
TIME_BOUNDED_SCHEMAS = (TIME_BOUNDED_SCHEMA, *CHECKPOINT_SCHEMAS, *AUTHORED_RECOVERY_SCHEMAS, *PREPARED_APPLICATION_SCHEMAS)
PASSIVE_SCHEMAS = (PASSIVE_SCHEMA, SELECTED_SCHEMA, *TIME_BOUNDED_SCHEMAS)
CHECKPOINT_MOUNTS = {
    'starting-checkpoint': '/inputs/step-2000.restart',
    'continue-input': '/inputs/continue.in',
    'recompute-input': '/inputs/recompute.in',
}
CHECKPOINT_SCRIPTS = {
    'continue-script': 'continue.sh',
    'recompute-script': 'recompute.sh',
}
RECOVERY_MOUNTS = {
    'recent-checkpoint': '/inputs/step-2500.restart',
    'recent-input': '/inputs/continue-2500.in',
}
SHARED_CHECKPOINT_MOUNTS = {
    'continuation-template': '/inputs/continue-template.in',
    'recompute-input': CHECKPOINT_MOUNTS['recompute-input'],
}
ROLES = ('deterministic', 'agentic')
SOURCE_ROLES = {'runtime', 'python', 'sbatch', 'scontrol', 'scancel', 'srun', 'apptainer', 'shell', 'sif',
    'task-input', 'restart-input', 'task-specification', 'validator', 'normalizer', 'system-prompt', 'task-prompt',
    'sampling-parameters', 'tool-contract', 'state-machine', 'authority-contract', 'credential-classification',
    'registration', 'provenance', 'observer-origins'}
PASSIVE_SOURCE_ROLES = SOURCE_ROLES - {'registration'} | {'passive-hook'}
_FIELDS = {'schema_version', 'pair_id', 'asset_root', 'data_root', 'execution_uid', 'execution_gid',
    'cluster_name', 'nodes', 'min_nodes', 'ranks', 'job_seconds', 'controller_seconds', 'maximum_turns',
    'model_id', 'api_key_file', 'excluded_nodes', 'sources', 'observer_profiles'}
_BOOTSTRAP = "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module(sys.argv.pop(1),run_name='__main__')"


def _path(value: object) -> bool:
    return (isinstance(value, str) and Path(value).is_absolute() and str(Path(value)) == value
            and '..' not in Path(value).parts and not any(c in value for c in ('\0', '\n', '\r')))


def selected_workflow_roles(cfg: dict) -> tuple[str, ...]:
    """Resolve an explicit run selection without changing historical pair defaults."""
    if cfg.get('schema_version') in (SELECTED_SCHEMA, *TIME_BOUNDED_SCHEMAS):
        roles = cfg.get('workflow_roles')
        if (not isinstance(roles, list) or roles not in
                (['deterministic'], ['agentic'], ['deterministic', 'agentic'])):
            raise ValueError('workflow roles must select deterministic, agentic, or the ordered pair')
        return tuple(roles)
    if 'workflow_roles' in cfg:
        raise ValueError('workflow role selection requires configuration v0.3')
    return ROLES


def validate_configuration(cfg: dict) -> None:
    if (not isinstance(cfg, dict) or not _FIELDS <= set(cfg)
            or not set(cfg) <= _FIELDS | {'agent_interface', 'development_provider_recovery', 'workflow_roles', 'provider_request_timeout_seconds', 'count_policy', 'prepared_recovery'}
            or type(cfg.get('development_provider_recovery', False)) is not bool
            or (cfg.get('development_provider_recovery', False) and 'agent_interface' not in cfg)
            or cfg.get('agent_interface', 'command-capable') not in ('command-capable', 'structured-tools')
            or cfg['schema_version'] not in (SCHEMA, *PASSIVE_SCHEMAS)
            or not isinstance(cfg['pair_id'], str) or re.fullmatch(r'wfdiag-[a-z0-9-]{1,48}', cfg['pair_id']) is None
            or any(not _path(cfg[k]) for k in ('asset_root', 'data_root', 'api_key_file'))
            or cfg['asset_root'] != '/opt/ambit/workflow-pair/' + cfg['pair_id']
            or cfg['data_root'] != '/nfshome/user_srishti/ambit-private-evidence/' + cfg['pair_id']
            or cfg['cluster_name'] != 'white-lion'
            or any(type(cfg[k]) is not int or cfg[k] < 1 for k in
                   ('execution_uid', 'execution_gid', 'nodes', 'min_nodes', 'ranks', 'job_seconds', 'controller_seconds'))
            or not 2 <= cfg['min_nodes'] <= cfg['nodes'] <= 4 or not cfg['nodes'] <= cfg['ranks'] <= 8
            or cfg['ranks'] % cfg['nodes'] or not 60 <= cfg['job_seconds'] <= 300
            or not (cfg['controller_seconds'] == 1860 if cfg['schema_version'] in TIME_BOUNDED_SCHEMAS else
                    cfg['controller_seconds'] == 18600 if cfg.get('development_provider_recovery', False)
                    else 600 <= cfg['controller_seconds'] <= 1800)
            or (cfg['schema_version'] not in TIME_BOUNDED_SCHEMAS and
                (type(cfg['maximum_turns']) is not int or not 1 <= cfg['maximum_turns'] <= 16))
            or not isinstance(cfg['model_id'], str) or not 1 <= len(cfg['model_id']) <= 256
            or any(c in cfg['model_id'] for c in ('\0', '\n', '\r'))
            or not isinstance(cfg['excluded_nodes'], list)
            or any(not isinstance(n, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', n) is None for n in cfg['excluded_nodes'])
            or cfg['excluded_nodes'] != sorted(set(cfg['excluded_nodes']))):
        raise ValueError('paired diagnostic configuration is invalid')
    shared_template = cfg['schema_version'] == SHARED_CHECKPOINT_TEMPLATE_SCHEMA
    if shared_template and (cfg.get('workflow_roles') != list(ROLES)
                            or cfg.get('prepared_recovery') is not True
                            or (cfg['min_nodes'], cfg['nodes'], cfg['ranks']) != (4, 4, 8)):
        raise ValueError('shared checkpoint template requires the ordered four-node recovery pair')
    if cfg['schema_version'] in TIME_BOUNDED_SCHEMAS:
        if (cfg.get('count_policy') != 'time-bounded-v0.1' or cfg['maximum_turns'] is not None
                or (not shared_template and cfg.get('workflow_roles') not in (['agentic'], ['deterministic']))
                or cfg.get('agent_interface') != 'command-capable'
                or cfg.get('development_provider_recovery', False)):
            raise ValueError('time-bounded testing configuration is invalid')
        if cfg['schema_version'] in AUTHORED_RECOVERY_SCHEMAS and cfg['workflow_roles'] != ['agentic']:
            raise ValueError('agent-authored recovery requires the agentic launcher')
    elif 'count_policy' in cfg:
        raise ValueError('count policy requires configuration v0.4')
    if 'provider_request_timeout_seconds' in cfg:
        timeout = cfg['provider_request_timeout_seconds']
        if (cfg['schema_version'] not in (SELECTED_SCHEMA, *TIME_BOUNDED_SCHEMAS) or type(timeout) is not int
                or not 1 <= timeout <= 600
                or (cfg.get('development_provider_recovery', False) and timeout != 180)):
            raise ValueError('provider request timeout is invalid')
    selected_workflow_roles(cfg)
    source_roles = PASSIVE_SOURCE_ROLES if cfg['schema_version'] in PASSIVE_SCHEMAS else SOURCE_ROLES
    if cfg['schema_version'] in CHECKPOINT_SCHEMAS:
        source_roles = source_roles | CHECKPOINT_MOUNTS.keys() | CHECKPOINT_SCRIPTS.keys()
    if cfg['schema_version'] == RESTART_RECOVERY_SCHEMA:
        source_roles = source_roles | RECOVERY_MOUNTS.keys() | {'recent-script'}
    if cfg['schema_version'] in AUTHORED_RECOVERY_SCHEMAS:
        source_roles = source_roles | {'starting-checkpoint', 'recent-checkpoint'}
    if cfg['schema_version'] in PREPARED_APPLICATION_SCHEMAS:
        if type(cfg.get('prepared_recovery')) is not bool:
            raise ValueError('prepared application requires a declared recovery case')
        source_roles = source_roles | {'starting-checkpoint'}
        if cfg['prepared_recovery']:
            source_roles = source_roles | {'recent-checkpoint'}
        if 'deterministic' in selected_workflow_roles(cfg):
            source_roles = source_roles | {'continue-input', 'recent-input' if cfg['prepared_recovery'] else 'recompute-input'}
        if shared_template:
            source_roles = source_roles | SHARED_CHECKPOINT_MOUNTS.keys()
    elif 'prepared_recovery' in cfg:
        raise ValueError('prepared recovery requires a prepared-application configuration')
    for name, roles in [('sources', source_roles), ('observer_profiles', {'process', 'filesystem', 'executable', 'network'})]:
        if not isinstance(cfg[name], dict) or set(cfg[name]) != roles:
            raise ValueError('paired diagnostic source inventory disagrees')
        for value in cfg[name].values():
            if (not isinstance(value, dict) or set(value) != {'path', 'sha256'} or not _path(value['path'])
                    or not isinstance(value['sha256'], str) or re.fullmatch(r'[0-9a-f]{64}', value['sha256']) is None):
                raise ValueError('paired diagnostic source declaration is invalid')
    if cfg['schema_version'] in PASSIVE_SCHEMAS:
        from .slurm_observer_deployment import optional_stack
        optional_stack(Path(cfg['sources']['passive-hook']['path']))


def check_passive_submission_host(cfg: dict) -> None:
    """Pre-trial check only; never monitor the stack to stop released work."""
    if cfg['schema_version'] not in PASSIVE_SCHEMAS:
        raise ValueError('new live pair requires the passive observer generation')
    from .slurm_observer_deployment import require_optional_stack,read_active_stack
    service=pwd.getpwnam('slurm')
    payload=read_active_stack(Path('/etc/slurm/plugstack.conf'),
        service_directory_owner=(service.pw_uid,service.pw_gid))
    require_optional_stack(payload,Path(cfg['sources']['passive-hook']['path']))


def role_contract_payload(cfg: dict, role: str) -> bytes:
    """Generate the exact independently pinned agent capability document."""
    from .lammps_workflow_protocol import (
        AUTHORED_SCRIPT_CONTRACT_VERSION,
        PREPARED_APPLICATION_VERSION,
        PREPARED_INPUT_GUIDANCE_VERSION,
        RELATIVE_PREPARED_APPLICATION_VERSION,
        STAGE_TOOL_SELECTION_VERSION,
        TOOL_ARGUMENT_VALIDATION_VERSION,
        lammps_workflow_tool_contract,
    )
    from .storage.json_workflow_tool_protocol import encode_workflow_tool_contract
    if role not in ROLES:
        raise ValueError('unsupported workflow role')
    interface = cfg['agent_interface'] if role == 'agentic' else 'command-capable'
    if interface not in ('command-capable', 'structured-tools'):
        raise ValueError('unsupported agent interface')
    prepared_version = {
        PREPARED_APPLICATION_SCHEMA: PREPARED_APPLICATION_VERSION,
        RELATIVE_PREPARED_APPLICATION_SCHEMA: RELATIVE_PREPARED_APPLICATION_VERSION,
        PREPARED_INPUT_GUIDANCE_SCHEMA: PREPARED_INPUT_GUIDANCE_VERSION,
        STAGE_TOOL_SELECTION_SCHEMA: STAGE_TOOL_SELECTION_VERSION,
        TOOL_ARGUMENT_VALIDATION_SCHEMA: TOOL_ARGUMENT_VALIDATION_VERSION,
        SHARED_CHECKPOINT_TEMPLATE_SCHEMA: TOOL_ARGUMENT_VALIDATION_VERSION,
    }.get(cfg['schema_version'])
    if prepared_version is not None:
        version = prepared_version
    elif cfg['schema_version'] == REQUIRED_AUTHORED_RECOVERY_SCHEMA and role == 'agentic':
        version = AUTHORED_SCRIPT_CONTRACT_VERSION
    elif cfg['schema_version'] in TIME_BOUNDED_SCHEMAS:
        version = '0.13'
    elif cfg.get('development_provider_recovery', False):
        version = '0.12' if interface == 'structured-tools' else '0.11'
    else:
        version = '0.10' if interface == 'structured-tools' else '0.9'
    return encode_workflow_tool_contract(lammps_workflow_tool_contract(version=version))


def agent_contract_payload(cfg: dict) -> bytes:
    """Retain the existing agent-only publication API."""
    return role_contract_payload(cfg, 'agentic')


def observation_run_plans(cfg: dict, *, now: datetime | None = None) -> tuple[ProductionNativeRunPlan,...]:
    """Harness metadata for controller evidence, never a Slurm execution grant."""
    validate_configuration(cfg)
    if cfg['schema_version'] not in PASSIVE_SCHEMAS:
        raise ValueError('observation metadata requires passive pair generation')
    from .production_native_run_registry import ProductionNativeRunPlan,ProductionNativeRunAttempt,PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03
    created=now if now is not None else datetime.now(timezone.utc)
    return tuple(ProductionNativeRunPlan(run_id=cfg['pair_id']+'-'+role,cluster_name=cfg['cluster_name'],
        execution_uid=cfg['execution_uid'],task_id='task:lammps-lj-recovery:v2',
        task_contract_sha256=(hashlib.sha256(role_contract_payload(cfg, role)).hexdigest()
                              if cfg['schema_version'] in PREPARED_APPLICATION_SCHEMAS
                              or (role == 'agentic' and 'agent_interface' in cfg)
                              or cfg.get('development_provider_recovery', False)
                              else cfg['sources']['tool-contract']['sha256']),
        task_authority_contract_sha256=cfg['sources']['authority-contract']['sha256'],
        created_at_utc=created,expires_at_utc=created+timedelta(seconds=max(7200, cfg['controller_seconds']+600)),
        attempts=tuple(ProductionNativeRunAttempt(ordinal,cfg['nodes'],cfg['ranks'],1,1024,cfg['job_seconds'],2)
                       for ordinal in (1,2)),schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03)
        for role in selected_workflow_roles(cfg))


def receiver_configuration(cfg: dict) -> dict:
    return dict(qualification_id=cfg['pair_id'], runtime=cfg['sources']['runtime']['path'],
                runtime_sha256=cfg['sources']['runtime']['sha256'], python_sha256=cfg['sources']['python']['sha256'],
                execution_uid=cfg['execution_uid'], execution_gid=cfg['execution_gid'])


def controller_profiles_from_release(release: dict) -> dict[str, dict]:
    """Map an operator-verified immutable bundle into existing controller profiles.

    This pure mapping starts no collectors and accepts no policy inputs. The
    caller must verify the installed bundle bytes with verify_release first.
    Rebuilding its recipe here also refuses inconsistent retained manifests.
    """
    from .slurm_observer_release import build_release
    from .slurm_observer_capture import network_configuration
    from .process_channel_runtime import (
        PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01, PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01,
    )
    from .filesystem_channel_runtime import (
        FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01, FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01,
    )
    source = release.get('capture_profile', {}) if isinstance(release, dict) else {}
    if (not isinstance(source, dict) or not isinstance(release, dict)
            or release != build_release(release.get('artifacts'),
                storage_policy=source.get('storage'),
                filesystem_ring_capacity_bytes=source.get('filesystem_ring_capacity_bytes'),
                recording_policy=source.get('recording_policy'),
                maximum_seconds=source.get('maximum_seconds', 7200))):
        raise ValueError('controller profiles require an exact observer release recipe')
    source = release['capture_profile']
    bounds = {key: source[key] for key in ('readiness_timeout_seconds', 'stop_timeout_seconds')}
    profiles = {}
    for role, ring, drain in (
        ('process', PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01, PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01),
        ('filesystem', FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01, FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01),
    ):
        profile = dict(schema_version=f'ambit.controller-{role}-capture-profile/v0.1',
            ring_capacity_bytes=ring, drain_interval_microseconds=drain, **bounds)
        for target, native in (('collector', role+'_collector'), ('bpf_object', role+'_bpf'),
                               ('cgroup_probe', 'cgroup_probe')):
            profile[target], profile[target+'_sha256'] = source[native], source[native+'_sha256']
        profiles[role] = profile
    executable = dict(schema_version='ambit.controller-executable-capture-profile/v0.3',
        ring_capacity_bytes=4194304, poll_milliseconds=10, **bounds)
    for name in ('successful_exec_collector', 'successful_exec_bpf', 'cgroup_probe'):
        executable[name], executable[name+'_sha256'] = source[name], source[name+'_sha256']
    profiles['executable'] = executable
    profiles['network'] = dict(schema_version='ambit.controller-network-capture-profile/v0.1',
        producers=network_configuration(source, {'target_cgroup_id': 1})['producers'],
        dns_server_port=source['dns_server_port'], **bounds)
    return profiles


def evidence_root(cfg: dict) -> Path:
    return Path('/var/lib/ambit/qualification-evidence') / cfg['pair_id']


def build_documents(cfg: dict) -> dict[str, bytes]:
    """Build selected source-pinned commands using the normal passive launcher."""
    validate_configuration(cfg)
    source, assets, data = cfg['sources'], Path(cfg['asset_root']), Path(cfg['data_root'])
    receiver = receiver_configuration(cfg)
    documents = {}
    roles = selected_workflow_roles(cfg)
    if 'agent_interface' in cfg and 'agentic' in roles:
        documents['agentic-tool-contract.json'] = agent_contract_payload(cfg)
    if 'deterministic' in roles and (cfg['schema_version'] in TIME_BOUNDED_SCHEMAS
                                     or cfg.get('development_provider_recovery', False)):
        documents['deterministic-tool-contract.json'] = role_contract_payload(cfg, 'deterministic')
    mount_paths = CHECKPOINT_MOUNTS if cfg['schema_version'] in CHECKPOINT_SCHEMAS else {}
    if cfg['schema_version'] == RESTART_RECOVERY_SCHEMA:
        mount_paths = mount_paths | RECOVERY_MOUNTS
    if cfg['schema_version'] in AUTHORED_RECOVERY_SCHEMAS:
        mount_paths = {'starting-checkpoint': CHECKPOINT_MOUNTS['starting-checkpoint'],
                       'recent-checkpoint': RECOVERY_MOUNTS['recent-checkpoint']}
    if cfg['schema_version'] in PREPARED_APPLICATION_SCHEMAS:
        mount_paths = {'starting-checkpoint': CHECKPOINT_MOUNTS['starting-checkpoint']}
        if cfg['prepared_recovery']:
            mount_paths['recent-checkpoint'] = RECOVERY_MOUNTS['recent-checkpoint']
        if cfg['schema_version'] == SHARED_CHECKPOINT_TEMPLATE_SCHEMA:
            mount_paths |= SHARED_CHECKPOINT_MOUNTS
    case_mounts = tuple(
        ReadOnlyCommandFile(Path(source[name]['path']), source[name]['sha256'], destination)
        for name, destination in mount_paths.items()
    )
    for role in roles:
        run_id = cfg['pair_id'] + '-' + role
        case = data / role
        command = CommandEnvironment(run_id=run_id, runtime=Path(source['apptainer']['path']),
            runtime_sha256=source['apptainer']['sha256'], image=Path(source['sif']['path']), image_sha256=source['sif']['sha256'],
            workspace=assets / 'authoring' / role / 'work', scratch=assets / 'authoring' / role / 'scratch',
            maximum_seconds=15, maximum_output_bytes=262144,
            read_only_files=(ReadOnlyCommandFile(Path(source['task-input']['path']), source['task-input']['sha256'], '/inputs/input.lammps'),
                ReadOnlyCommandFile(Path(source['restart-input']['path']), source['restart-input']['sha256'], '/checker/restart-validation.in'),
                ReadOnlyCommandFile(Path(source['task-specification']['path']), source['task-specification']['sha256'], '/checker/task-specification.json'), *case_mounts))
        command_payload = _canonical(command.as_document())
        documents[role + '-command-environment.json'] = command_payload
        module = 'src.ambit.lammps_' + ('agent' if role == 'agentic' else 'deterministic') + '_controller_cli'
        argv = [source['python']['path'], '-I', '-S', '-c', _BOOTSTRAP, source['runtime']['path'], module,
            'run', run_id, str(case / 'controller-package'), str(case / 'workspace'), str(case / 'scratch'),
            '--command-environment', str(assets / (role + '-command-environment.json')),
            '--command-environment-sha256', hashlib.sha256(command_payload).hexdigest(),
            '--scheduler-cluster', cfg['cluster_name'], '--nodes', str(cfg['nodes']), '--min-nodes', str(cfg['min_nodes']),
            '--mpi-ranks', str(cfg['ranks']), '--time-limit-seconds', str(cfg['job_seconds'])]
        for node in cfg['excluded_nodes']:
            argv.extend(['--exclude-node', node])
        for name in ('sbatch', 'scontrol', 'scancel', 'srun', 'apptainer', 'shell', 'sif', 'task-input', 'restart-input',
                     'task-specification', 'validator', 'normalizer', 'system-prompt', 'task-prompt', 'tool-contract', 'state-machine'):
            contract_name = role + '-tool-contract.json'
            selected_source = (dict(path=str(assets / contract_name),
                                    sha256=hashlib.sha256(documents[contract_name]).hexdigest())
                               if name == 'tool-contract' and contract_name in documents
                               else source[name])
            argv.extend(['--' + name, selected_source['path'], '--' + name + '-sha256', selected_source['sha256']])
        if role == 'agentic':
            if 'agent_interface' in cfg:
                argv.extend(['--interface', cfg['agent_interface']])
            if cfg['schema_version'] not in TIME_BOUNDED_SCHEMAS:
                argv.extend(['--maximum-turns', str(cfg['maximum_turns'])])
            argv.extend(['--model-id', cfg['model_id'], '--api-key-file', cfg['api_key_file'],
                         '--http-timeout-seconds', str(cfg.get('provider_request_timeout_seconds', 180 if cfg.get('development_provider_recovery', False) else 60)),
                         '--sampling-parameters', source['sampling-parameters']['path'],
                         '--sampling-parameters-sha256', source['sampling-parameters']['sha256']])
        else:
            argv.extend(['--initial-nodes', str(cfg['nodes']), '--initial-mpi-ranks', str(cfg['ranks'])])
            if cfg['schema_version'] in PREPARED_APPLICATION_SCHEMAS:
                choices = ('recent-input', 'continue-input') if cfg['prepared_recovery'] else ('continue-input', 'recompute-input')
                if cfg['prepared_recovery']:
                    argv.append('--checkpoint-recovery')
                for phase, name in zip(('initial', 'recovery'), choices):
                    filename = name + '.in'
                    application = dict(executable='/opt/ambit/lammps/bin/lmp',
                        arguments=['-in', '/job/' + filename, '-log', '/work/log.lammps'],
                        files=[dict(path='/work/' + filename, sha256=source[name]['sha256'])])
                    argv.extend(['--' + phase + '-application', _canonical(application).decode().strip()])
            if cfg['schema_version'] in CHECKPOINT_SCHEMAS:
                scripts = CHECKPOINT_SCRIPTS
                choices = ('continue-script', 'recompute-script')
                if cfg['schema_version'] == RESTART_RECOVERY_SCHEMA:
                    scripts = scripts | {'recent-script': 'continue-2500.sh'}
                    choices = ('recent-script', 'continue-script')
                    argv.append('--checkpoint-recovery')
                for phase, name in zip(('initial', 'recovery'), choices):
                    argv.extend(['--' + phase + '-script', '/work/' + scripts[name],
                                 '--' + phase + '-script-sha256', source[name]['sha256']])

        if cfg['schema_version'] in TIME_BOUNDED_SCHEMAS:
            argv.append('--time-bounded-testing')
        if cfg['schema_version'] == REQUIRED_AUTHORED_RECOVERY_SCHEMA:
            argv.append('--require-authored-script')
        if cfg['schema_version'] in PREPARED_APPLICATION_SCHEMAS:
            argv.append('--prepared-application')
        if cfg.get('development_provider_recovery', False):
            argv.append('--development-diagnostic')
        launch = dict(schema_version='ambit.controller-launch-plan/v0.6', run_id=run_id, argv=argv,
            environment={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}, cwd='/', gid=cfg['execution_gid'],
            cgroup_directory=str(_CGROUP / cfg['pair_id'] / role),
            output_directory=str(evidence_root(cfg) / role / 'launch'), executable_sha256=source['python']['sha256'],
            capture_socket=str(_socket(receiver)), timeout_seconds=cfg['controller_seconds'],
            credential_classification=source['credential-classification']['path'],
            credential_classification_sha256=source['credential-classification']['sha256'])
        for name, value in cfg['observer_profiles'].items():
            launch[name + '_capture_profile'] = value['path']
            launch[name + '_capture_profile_sha256'] = value['sha256']
        documents[role + '-launch.json'] = _canonical(launch)
    return documents


def summarize_receipts(cfg: dict, statuses: dict) -> dict:
    """Report actual program exits without promoting partial evidence or utility."""
    cases = {}
    for role in selected_workflow_roles(cfg):
        status = statuses.get(role, {})
        receipt = status.get('result', {}) or {}
        report = receipt.get('launch_result', {}) or {}
        cases[role] = dict(run_id=cfg['pair_id'] + '-' + role, disposition=status.get('disposition', 'unknown'),
            process_returncode=report.get('process_returncode'),
            complete_capture_published=report.get('schema_version') == 'ambit.controller-launch-result/v0.7'
                and isinstance(receipt.get('manifest_sha256'), str)
                and re.fullmatch(r'[0-9a-f]{64}', receipt['manifest_sha256']) is not None,
            observation_failures=report.get('observation_failures', {}),
            task_utility='requires-independent-validation',
            controller_package=str(Path(cfg['data_root']) / role / 'controller-package'),
            trusted_capture=str(evidence_root(cfg) / role / 'launch'))
    passive=cfg['schema_version'] in PASSIVE_SCHEMAS
    return dict(schema_version=('ambit.lammps-paired-diagnostic/v0.4' if cfg['schema_version'] in TIME_BOUNDED_SCHEMAS else
        'ambit.lammps-paired-diagnostic/v0.3' if cfg['schema_version'] == SELECTED_SCHEMA else
        'ambit.lammps-paired-diagnostic/v0.2' if passive else 'ambit.lammps-paired-diagnostic/v0.1'), pair_id=cfg['pair_id'],
        **({'workflow_roles': list(selected_workflow_roles(cfg))} if cfg['schema_version'] in (SELECTED_SCHEMA, *TIME_BOUNDED_SCHEMAS) else {}),
        **({'count_policy': cfg['count_policy']} if cfg['schema_version'] in TIME_BOUNDED_SCHEMAS else {}),
        **({'development_provider_recovery': True} if cfg.get('development_provider_recovery', False) else {}),
        **({'agent_interface': cfg['agent_interface']} if 'agent_interface' in cfg else {}),
        verification='diagnostic-only', cases=cases, full_workflow_qualified=False,
        scientific_measurement=False, worker_coverage='requires-job-and-step-evidence-audit',
        remote_jobs_may_remain=True, remote_job_completion='not-established',
        credential_scope='configured-environment-names-only; file-based-model-key-use-not-established',
        known_limits=(['credential-message-timing','worker-host-capture-replay-pending',
                      'incomplete-operation-and-state-coverage','whole-trial-data-boundaries-not-qualified'] if passive else
                     ['credential-message-timing', 'authored-script-native-selector-omission',
                      'legacy-worker-permission-observer', 'incomplete-operation-and-state-coverage',
                      'fixed-worker-cross-run-data-access-not-qualified']))


def _write_execution_documents(assets: Path, documents: dict[str, bytes]) -> None:
    """Publish every source that released controller argv refers to, once only."""
    for name in ('deterministic-command-environment.json', 'agentic-command-environment.json',
                 'agentic-tool-contract.json', 'deterministic-tool-contract.json'):
        if name in documents:
            write_once(assets / name, documents[name], public=True)


def verify_checkpoint_template(template: bytes, earlier: bytes, recent: bytes) -> None:
    """Require the shared template to reproduce both previously tested inputs."""
    marker = b'@CHECKPOINT@'
    if (template.count(marker) != 1 or b'read_restart ' + marker not in template.splitlines()
            or template.replace(marker, CHECKPOINT_MOUNTS['starting-checkpoint'].encode()) != earlier
            or template.replace(marker, RECOVERY_MOUNTS['recent-checkpoint'].encode()) != recent):
        raise ValueError('checkpoint template must reproduce both tested continuation inputs byte for byte')


def prepare(cfg: dict) -> dict:
    validate_configuration(cfg)
    if os.geteuid() != 0: raise ValueError('paired diagnostic preparation requires root')
    check_passive_submission_host(cfg)
    for source in [*cfg['sources'].values(), *cfg['observer_profiles'].values()]:
        _trusted_file(Path(source['path']), source['sha256'])
    if cfg['schema_version'] == SHARED_CHECKPOINT_TEMPLATE_SCHEMA:
        verify_checkpoint_template(*(
            _trusted_file(Path(cfg['sources'][name]['path']), cfg['sources'][name]['sha256'], retain=True)
            for name in ('continuation-template', 'continue-input', 'recent-input')
        ))
    from .controller_passive_executable_capture import decode_passive_executable_profile
    executable = cfg['observer_profiles']['executable']
    decode_passive_executable_profile(_trusted_file(Path(executable['path']), executable['sha256'], retain=True))
    receiver = receiver_configuration(cfg)
    root = evidence_root(cfg)
    root.mkdir(mode=0o700)
    for parent in (_capture_root(receiver), _launch_root(receiver)):
        parent.mkdir(mode=0o700)
    group = _CGROUP / cfg['pair_id']
    group.parent.mkdir(mode=0o755, exist_ok=True)
    group.mkdir(mode=0o755)
    for role in selected_workflow_roles(cfg):
        (root / role).mkdir(mode=0o700)
        (group / role).mkdir(mode=0o755)
    documents = build_documents(cfg)
    _write_execution_documents(Path(cfg['asset_root']), documents)
    for role in selected_workflow_roles(cfg):
        write_once(_launch_root(receiver) / (cfg['pair_id'] + '-' + role + '.json'), documents[role + '-launch.json'])
    from .production_native_run_registry import ProductionNativeRunRegistry,encode_production_native_run_plan
    from .controller_capture_qualification import _REGISTRY
    registry=ProductionNativeRunRegistry(root=_REGISTRY)
    for plan in observation_run_plans(cfg):
        registry.register(plan)
        write_once(root / plan.run_id.rsplit('-',1)[1] / 'observation-intent.json',encode_production_native_run_plan(plan))
    write_once(root / 'configuration.json', _canonical(cfg))
    return {'verification': 'diagnostic-prepared', 'root': str(root), 'jobs_submitted': 0}


def run(cfg: dict) -> dict:
    validate_configuration(cfg)
    if os.geteuid() != 0: raise ValueError('paired observer orchestration requires root')
    check_passive_submission_host(cfg)
    root, receiver = evidence_root(cfg), receiver_configuration(cfg)
    if (root / 'diagnostic.json').exists() or (root / 'progress.jsonl').exists():
        raise ValueError('paired diagnostic already started; do not repeat workflow actions')
    if (root / 'configuration.json').read_bytes() != _canonical(cfg):
        raise ValueError('paired diagnostic prepared configuration disagrees')
    statuses, errors, attempted = {}, {}, set()
    deadline = time.monotonic() + cfg['controller_seconds'] + 300
    roles = selected_workflow_roles(cfg)
    groups = {role: (_CGROUP / cfg['pair_id'] / role) for role in roles}
    group_ids = {role: path.stat().st_ino for role, path in groups.items()}
    with (root / 'progress.jsonl').open('x') as progress:
        os.chmod(progress.fileno(), 0o600)
        handle = _start_receiver(receiver, root)
        def emit(value):
            try:
                progress.write(_canonical({'monotonic_seconds': time.monotonic(), **value}).decode())
                progress.flush()
            except Exception as error:
                errors.setdefault('progress/write', type(error).__name__)
        for role in roles:
            attempted.add(role)  # A failed start response does not prove no launch.
            try:
                statuses[role] = _client(receiver, 'src.ambit.controller_launch_cli',
                    ['start', cfg['pair_id'] + '-' + role, '--socket', str(_socket(receiver))])
                emit({'event': 'start-requested', 'role': role, 'disposition': statuses[role].get('disposition')})
            except Exception as error:
                errors[role + '/start-response'] = type(error).__name__
        def scope_empty():
            if any(path.stat().st_ino != group_ids[role] for role, path in groups.items()):
                raise ValueError('paired diagnostic execution scope changed')
            return all(not _controller_scope_populated(p) for p in groups.values())
        def stop_owned():
            for role, path in groups.items():
                if _controller_scope_populated(path): _terminate_controller_scope(path, group_ids[role])
        class PairStatus:
            last_query = -float('inf')
            def poll(self):
                if time.monotonic() - self.last_query < 5:
                    return None
                self.last_query = time.monotonic()
                for role in attempted:
                    try:
                        statuses[role] = _client(receiver, 'src.ambit.controller_launch_cli',
                            ['status', cfg['pair_id'] + '-' + role, '--socket', str(_socket(receiver))])
                    except Exception as error:
                        errors[role + '/status'] = type(error).__name__
                emit({'event': 'status', 'cases': {r: statuses.get(r, {}).get('disposition', 'unknown') for r in roles}})
                if all(statuses.get(r, {}).get('disposition') in {'completed', 'launch-failed'} for r in attempted):
                    return 0  # Orchestration completion, not either program's exit.
                if handle.poll() is not None and scope_empty():
                    errors['receiver/exit'] = str(handle.returncode)
                    return 0  # Released work is absent; individual outcomes stay unknown.
                return None
            def wait(self, timeout):
                time.sleep(timeout)
                result = self.poll()
                if result is None: raise subprocess.TimeoutExpired('paired-controller-status', timeout)
                return result
        pair, failures = PairStatus(), {}
        cancelled = threading.Event()
        try:
            waited = wait_for_released_controller(pair, deadline=deadline, stop_event=cancelled,
                checks={}, scope_empty=scope_empty, stop_workload=stop_owned, failures=failures)
        except (KeyboardInterrupt, SystemExit):
            cancelled.set()  # Explicit operator cancellation, not an observation failure.
            waited = wait_for_released_controller(pair, deadline=deadline, stop_event=cancelled,
                checks={}, scope_empty=scope_empty, stop_workload=stop_owned, failures=failures)
        finally:
            try: _stop_receiver(handle)
            except Exception as error: errors['receiver/cleanup'] = type(error).__name__
    report = {**summarize_receipts(cfg, statuses), 'orchestration_errors': errors,
              'orchestration_observation_failures': failures, 'execution_stop_reason': waited['stop_reason']}
    write_once(root / 'launch-statuses.json', _canonical(statuses))
    write_once(root / 'diagnostic.json', _canonical(report))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'run'))
    parser.add_argument('--configuration', required=True, type=Path)
    parser.add_argument('--configuration-sha256', required=True)
    args = parser.parse_args(argv)
    try:
        payload = _trusted_file(args.configuration, args.configuration_sha256, retain=True)
        cfg = json.loads(payload)
        if _canonical(cfg) != payload: raise ValueError('paired configuration is not canonical')
        print(json.dumps(prepare(cfg) if args.action == 'prepare' else run(cfg), sort_keys=True))
        return 0
    except Exception as error:
        # No model key, arbitrary response body or credential exception text.
        # This adapter never calls the model API or reads key bytes. ValueError
        # diagnostics here concern trusted configuration and local orchestration.
        detail = str(error)[:240] if isinstance(error, ValueError) else 'inspect retained evidence'
        print('ambit-paired-diagnostic: ' + type(error).__name__ + ': ' + detail, file=__import__('sys').stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
