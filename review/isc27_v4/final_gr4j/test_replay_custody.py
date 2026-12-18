from pathlib import Path
import pytest
from sealed_replay import archived_parent


def test_relocated_trial_only_accepts_exact_custody_destination(tmp_path):
    live=tmp_path/'trials'
    archive=tmp_path/'archive'
    live.mkdir()
    archive.mkdir()
    slot='h-v4-lammps-101'
    (archive/slot).mkdir()
    (live/slot).symlink_to(archive/slot)
    assert archived_parent(live,archive,slot)==archive
    (live/slot).unlink()
    (live/slot).symlink_to(tmp_path/'other')
    with pytest.raises(ValueError):
        archived_parent(live,archive,slot)
    (live/slot).unlink()
    (live/slot).mkdir()
    assert archived_parent(live,archive,slot) is None
