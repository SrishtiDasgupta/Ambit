import hashlib

import pytest

from src.ambit.observed_cgroup_scope import scope_path, verify_scope
from src.ambit.slurm_observer_capture import decode_capture_profile
from src.ambit.slurm_observer_release import ARTIFACTS, build_release
from src.ambit.slurm_observer_service import _canonical


SCOPE = dict(kind="slurm-job", subject="15266", host="white-lion-node4",
             boot_id="0914af45-5b74-4e1b-9198-5bdffed641e9", cgroup_id=99128)
PINS = {key:hashlib.sha256(key.encode()).hexdigest() for key in ARTIFACTS}
STORAGE = dict(spool="/var/local/ambit/spool", archive="/nfshome/ambit/archive", workers=1,
               segment_bytes=1048576, segment_seconds=1, minimum_free_bytes=0,
               delivery_grace_seconds=5, worker_stop_seconds=5)


def test_scoped_manifest_binds_exact_job_and_changes_identity():
    baseline = build_release(PINS, storage_policy=STORAGE)
    scoped = build_release(PINS, storage_policy=STORAGE, observed_cgroup=SCOPE)
    profile = scoped["capture_profile"]
    assert scoped["release_id"] != baseline["release_id"]
    assert profile["capture_cgroup"] == "/sys/fs/cgroup/system.slice/slurmstepd.scope/job_15266"
    assert profile["observed_cgroup"] == SCOPE
    assert scoped["plugstack"].endswith(" observed-job=15266\n")
    assert decode_capture_profile(_canonical(profile)) == profile
    other = build_release(PINS, storage_policy=STORAGE, observed_cgroup=dict(SCOPE,cgroup_id=777))
    assert other["release_id"] != scoped["release_id"]


def test_rejects_root_and_unrelated_subtree_even_in_versioned_profile():
    scoped = build_release(PINS, storage_policy=STORAGE, observed_cgroup=SCOPE)["capture_profile"]
    for path in ("/sys/fs/cgroup","/sys/fs/cgroup/system.slice/slurmstepd.scope",
                 "/sys/fs/cgroup/system.slice/slurmstepd.scope/job_15267"):
        with pytest.raises(ValueError,match="exact scope"):
            decode_capture_profile(_canonical(dict(scoped,capture_cgroup=path)))


def test_rejects_wrong_host_boot_or_recreated_job_path():
    live = {k:SCOPE[k] for k in ("host","boot_id","cgroup_id")}
    verify_scope(SCOPE,path=scope_path(SCOPE),**live)
    for k,value in (("host","white-lion-node5"),("cgroup_id",11),("boot_id",None)):
        with pytest.raises(ValueError,match="admitted identity"):
            verify_scope(SCOPE,path=scope_path(SCOPE),**dict(live,**{k:value}))


def test_controller_scope_requires_private_name_and_cannot_override_filesystem():
    controller=dict(SCOPE,kind="controller",subject="e1-control-01",host="white-lion-login")
    assert scope_path(controller)=="/sys/fs/cgroup/ambit-observed/e1-control-01"
    assert build_release(PINS, storage_policy=STORAGE, observed_cgroup=controller)["plugstack"].endswith(
        " observed-job=none\n")
    with pytest.raises(ValueError):
        scope_path(dict(controller,subject="../../system.slice"))
    with pytest.raises(ValueError,match="every continuous source"):
        build_release(PINS,storage_policy=STORAGE,observed_cgroup=controller,
                      filesystem_capture_cgroup="/sys/fs/cgroup/root-scope")
