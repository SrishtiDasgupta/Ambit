from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.controller_capture import _canonical
from src.ambit.schemas.slurm_snapshot import SlurmSnapshotKind, SlurmSnapshotRequest
from src.ambit.slurm_reconciliation_artifacts import load_slurm_reconciliation_artifacts
from src.ambit.slurm_reconciliation_run import run_slurm_reconciliation
from src.ambit.slurm_reconciliation_source_replay import (
    materialize_slurm_source_binding, verify_slurm_source_binding,
)
from src.ambit.slurm_snapshot_collector import (
    SlurmCommandResult, SlurmSnapshotCollectorConfiguration, collect_slurm_snapshot,
)
from src.ambit.slurm_snapshot_normalization_run import run_slurm_snapshot_normalization
from src.ambit.storage.json_slurm_normalization import (
    read_slurm_normalization_report, read_slurm_normalized_snapshot,
    write_slurm_normalization_report, write_slurm_normalized_snapshot,
)
from src.ambit.storage.json_slurm_snapshot import read_slurm_snapshot_result, write_slurm_snapshot_result
from tests.ambit.test_controller_capture import store as capture_store
from tests.ambit.test_slurm_snapshot_normalizer import (
    Clock, accounting_step, encode, exit_value, meta, scontrol_job_payload, wrapped,
)


def source_fixture(root: Path, *, run_id: str, job_id: int = 14149,
                   incomplete: bool = False) -> tuple[dict, Path]:
    """Exercise real collectors/codecs/normalizers with explicit portable raw inputs."""
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    raw_root, normalized_root = root / 'raw', root / 'normalized'
    for path in (raw_root, normalized_root):
        path.mkdir(mode=0o700)
        path.chmod(0o700)
    job = scontrol_job_payload()
    job['jobs'][0]['job_id'] = job_id
    final = json.loads(json.dumps(job))
    final['jobs'][0]['job_state'] = ['COMPLETED']
    step = {'meta': meta('step'), 'steps': [{'cluster': 'white-lion', 'id': f'{job_id}.0',
        'name': 'sh', 'state': ['RUNNING'], 'partition': 'batch', 'nodes': 'white-lion-node3',
        'number_tasks': 1, 'number_cpus': 1, 'srun': {'host': 'white-lion-node3', 'pid': 18901},
        'time': {'start': wrapped(1791108471)}}], 'errors': [], 'warnings': []}
    accounting = {'meta': meta('sacct'), 'jobs': [{'cluster': 'white-lion', 'job_id': job_id,
        'name': 'ambit-identity-pilot', 'state': {'current': ['COMPLETED'], 'reason': 'None'},
        'partition': 'batch', 'nodes': 'white-lion-node3', 'allocation_nodes': 1,
        'time': {'submission': 1791108470, 'start': 1791108471, 'end': 1791108491},
        'exit_code': exit_value(), 'steps': [accounting_step(f'{job_id}.batch', 'batch'),
                                            accounting_step(f'{job_id}.0', 'sh')]}],
        'errors': [], 'warnings': []}
    pairs = {}
    for kind, payload in ((SlurmSnapshotKind.LIVE_JOB, job), (SlurmSnapshotKind.LIVE_STEP, step),
                          (SlurmSnapshotKind.FINAL_ACCOUNTING, accounting), (SlurmSnapshotKind.FINAL_JOB, final)):
        raw = collect_slurm_snapshot(root=raw_root,
            request=SlurmSnapshotRequest(snapshot_id=kind.value, run_id=run_id, kind=kind,
                cluster_name='white-lion', job_id=job_id,
                step_id='0' if kind is SlurmSnapshotKind.LIVE_STEP else None),
            configuration=SlurmSnapshotCollectorConfiguration(scontrol_path=Path('/usr/bin/scontrol'),
                sacct_path=Path('/usr/bin/sacct'), slurm_version='slurm 25.05.3',
                collector_host='login-a', timeout_seconds=10),
            runner=lambda argv, timeout, payload=payload, kind=kind: SlurmCommandResult(
                1 if incomplete and kind is SlurmSnapshotKind.FINAL_JOB else 0, encode(payload), b''),
            clock=Clock())
        normalized = run_slurm_snapshot_normalization(root=normalized_root,
            normalization_id=kind.value, source_snapshot_directory=raw, clock=Clock())
        pairs[kind.value] = (raw, normalized)
    artifacts = load_slurm_reconciliation_artifacts(run_id=run_id,
        **{kind.replace('-', '_') + '_directories': paths for kind, paths in pairs.items()})
    reconciliation = run_slurm_reconciliation(root=root, reconciliation_id='reconciliation',
        artifacts=artifacts, explicit_step_component='0', clock=Clock())
    return pairs, reconciliation


def fixture(tmp_path, *, incomplete=False):
    store, plan = capture_store(tmp_path)
    pairs, reconciliation = source_fixture(tmp_path / 'slurm-sources', run_id=plan.run_id,
                                           incomplete=incomplete)
    return store, pairs, reconciliation


@pytest.mark.parametrize('incomplete', [False, True])
def test_replays_raw_normalization_and_reconciliation_without_writing(tmp_path, incomplete):
    store, pairs, reconciliation = fixture(tmp_path, incomplete=incomplete)
    destination = tmp_path / 'slurm-sources.json'
    digest = materialize_slurm_source_binding(store=store, reconciliation=reconciliation,
        source_pairs=pairs, destination=destination)
    before = {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    replay = verify_slurm_source_binding(store=store, source_binding=destination, expected_sha256=digest)
    assert replay.result.disposition.value == ('incomplete' if incomplete else 'consistent')
    assert {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()} == before


def test_changed_raw_bytes_cannot_reuse_the_bound_sources(tmp_path):
    store, pairs, reconciliation = fixture(tmp_path)
    destination = tmp_path / 'slurm-sources.json'
    digest = materialize_slurm_source_binding(store=store, reconciliation=reconciliation,
        source_pairs=pairs, destination=destination)
    (pairs['live-job'][0] / 'stdout.json').write_bytes(b'{}\n')
    with pytest.raises(ValueError, match='source tree digest'):
        verify_slurm_source_binding(store=store, source_binding=destination, expected_sha256=digest)


def test_resealed_normalized_observation_must_still_match_raw_json(tmp_path):
    store, pairs, reconciliation = fixture(tmp_path)
    normalized = pairs['live-job'][1]
    observation_path, report_path = normalized / 'observation.json', normalized / 'normalization-report.json'
    observation = read_slurm_normalized_snapshot(observation_path)
    report = read_slurm_normalization_report(report_path)
    observation_path.unlink()  # Deliberately corrupt a disposable test fixture only.
    write_slurm_normalized_snapshot(observation_path,
        replace(observation, job=replace(observation.job, name='substituted')))
    report_path.unlink()
    payload = observation_path.read_bytes()
    write_slurm_normalization_report(report_path, replace(report,
        observation_sha256=hashlib.sha256(payload).hexdigest(), observation_size_bytes=len(payload)))
    destination = tmp_path / 'must-not-publish.json'
    with pytest.raises(ValueError, match='normalization replay'):
        materialize_slurm_source_binding(store=store, reconciliation=reconciliation,
            source_pairs=pairs, destination=destination)
    assert not destination.exists()


@pytest.mark.parametrize('changes', [{'record_count': 2}, {'warning_count': 1},
                                    {'command_argv': ('/usr/bin/scontrol', '--json', 'show', 'job', '999')}])
def test_resealed_collector_summary_or_selector_cannot_disagree_with_raw(tmp_path, changes):
    store, pairs, reconciliation = fixture(tmp_path)
    sidecar = pairs['live-job'][0] / 'snapshot.json'
    value = read_slurm_snapshot_result(sidecar)
    sidecar.unlink()
    write_slurm_snapshot_result(sidecar, replace(value, **changes))
    with pytest.raises(ValueError, match='collector replay'):
        materialize_slurm_source_binding(store=store, reconciliation=reconciliation,
            source_pairs=pairs, destination=tmp_path / 'must-not-publish.json')
    assert not (tmp_path / 'must-not-publish.json').exists()


@pytest.mark.parametrize('change', ['missing-kind', 'duplicate-directory', 'symlink', 'extra-file'])
def test_refuses_incomplete_aliased_or_unindexed_source_boundaries(tmp_path, change):
    store, pairs, reconciliation = fixture(tmp_path)
    if change == 'missing-kind':
        pairs.pop('live-step')
    elif change == 'duplicate-directory':
        pairs['live-step'] = pairs['live-job']
    elif change == 'symlink':
        alias = tmp_path / 'alias'
        alias.symlink_to(pairs['live-job'][0], target_is_directory=True)
        pairs['live-job'] = (alias, pairs['live-job'][1])
    else:
        (pairs['live-job'][0] / 'extra').write_bytes(b'unindexed')
    with pytest.raises(ValueError):
        materialize_slurm_source_binding(store=store, reconciliation=reconciliation,
            source_pairs=pairs, destination=tmp_path / 'must-not-publish.json')
    assert not (tmp_path / 'must-not-publish.json').exists()


def test_pair_only_binding_cannot_replace_raw_source_binding(tmp_path):
    store, pairs, reconciliation = fixture(tmp_path)
    destination = tmp_path / 'slurm-sources.json'
    materialize_slurm_source_binding(store=store, reconciliation=reconciliation,
        source_pairs=pairs, destination=destination)
    value = json.loads(destination.read_bytes())
    value.pop('snapshots')
    destination.chmod(0o600)
    destination.write_bytes(_canonical(value))
    destination.chmod(0o400)
    with pytest.raises(ValueError, match='source binding'):
        verify_slurm_source_binding(store=store, source_binding=destination,
            expected_sha256=hashlib.sha256(destination.read_bytes()).hexdigest())


def test_binding_cannot_be_published_inside_a_retained_source(tmp_path):
    store, pairs, reconciliation = fixture(tmp_path)
    before = {p: p.read_bytes() for p in (tmp_path / 'slurm-sources').rglob('*') if p.is_file()}
    with pytest.raises(ValueError, match='destination overlaps'):
        materialize_slurm_source_binding(store=store, reconciliation=reconciliation,
            source_pairs=pairs, destination=pairs['live-job'][0] / 'source-binding.json')
    assert {p: p.read_bytes() for p in (tmp_path / 'slurm-sources').rglob('*') if p.is_file()} == before


def test_admin_cli_binds_and_replays_the_actual_raw_source_selection(tmp_path, monkeypatch, capsys):
    from src.ambit import controller_capture_cli as cli
    store, pairs, reconciliation = fixture(tmp_path)
    monkeypatch.setattr(cli, '_configuration', lambda args: store)
    monkeypatch.setattr(cli, 'require_pinned_runtime', lambda *args: None)
    common = ['--registry-root', str(tmp_path), '--capture-root', str(store.root),
              '--runtime', str(tmp_path / 'runtime.pyz'), '--runtime-sha256', 'a' * 64,
              '--python-sha256', 'b' * 64]
    arguments = []
    for kind, paths in pairs.items():
        arguments.extend(['--' + kind, *(str(path) for path in paths)])
    destination = tmp_path / 'source-binding.json'
    assert cli.main(['bind-slurm-sources', *common, *arguments,
        '--slurm-reconciliation', str(reconciliation), '--destination', str(destination)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['disposition'] == 'consistent'
    assert result['platform_qualified'] is False
    assert cli.main(['verify-slurm-sources', *common, '--slurm-sources', str(destination),
        '--slurm-sources-sha256', result['source_binding_sha256']]) == 0
    assert json.loads(capsys.readouterr().out) == result
