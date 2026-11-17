"""Release identity binds storage policy without changing legacy recipes."""
import copy
import hashlib
import json
import os

import pytest

from src.ambit.slurm_observer_release import build_release, stage_release, verify_release
from tests.ambit.test_slurm_observer_release import inputs


def policy(tmp_path):
    return dict(spool=str(tmp_path / 'spool'), archive=str(tmp_path / 'archive'), workers=2,
        segment_bytes=16777216, segment_seconds=30, minimum_free_bytes=1073741824,
        delivery_grace_seconds=30, worker_stop_seconds=5)


def test_storage_policy_is_part_of_immutable_release_identity(tmp_path):
    incoming, parent, pins = inputs(tmp_path)
    selected = policy(tmp_path)
    legacy = build_release(pins)
    release = stage_release(incoming, parent, pins, storage_policy=selected, trusted_uid=os.geteuid())
    assert release['schema_version'] == 'ambit.slurm-observer-release/v0.2'
    assert release['capture_profile']['schema_version'].endswith('/v0.4')
    assert 'maximum_output_bytes' not in release['capture_profile']
    assert release['capture_profile']['storage'] == selected
    assert release['release_id'] != legacy['release_id']
    assert verify_release(parent / release['release_id'], trusted_uid=os.geteuid()) == release
    changed = dict(selected, workers=3)
    assert build_release(pins, storage_policy=changed)['release_id'] != release['release_id']
    assert build_release(pins) == legacy


def test_resealed_storage_substitution_is_not_accepted(tmp_path):
    incoming, parent, pins = inputs(tmp_path)
    release = stage_release(incoming, parent, pins, storage_policy=policy(tmp_path), trusted_uid=os.geteuid())
    root = parent / release['release_id']
    path = root / 'release.json'
    altered = copy.deepcopy(release)
    altered['capture_profile']['storage']['archive'] += '-different'
    path.chmod(0o600)
    path.write_text(json.dumps(altered, sort_keys=True, separators=(',', ':')) + '\n')
    path.chmod(0o444)
    with pytest.raises(ValueError, match='identity'):
        verify_release(root, trusted_uid=os.geteuid())
