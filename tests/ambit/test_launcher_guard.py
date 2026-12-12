import hashlib

import pytest

from src.ambit.isc_launcher_guard import environment_verdict, generation_guard, merge_inventories


def sacct(job, *lines):
    return b"Environment used for " + job.encode() + b" (must be batch to display)\n" + b"-" * 80 + b"\n" + b"\n".join(lines) + b"\n"


@pytest.mark.parametrize(("raw", "status"), [
    (sacct("9", b"HOME=/project", b"LD_PRELOAD="), "pass"),
    (sacct("9", b"LD_PRELOAD=/home/a.so"), "loader-environment"),
    (sacct("9", b"LD_AUDIT=hook"), "loader-environment"),
    (sacct("9", b"LD_LIBRARY_PATH=."), "loader-environment"),
    (sacct("8", b"USER=test"), "unverified-job-environment"),
    (sacct("9", b"NONE"), "missing-job-environment"),
    (sacct("9", b"X=x", b"X=y"), "unverified-job-environment"),
    (sacct("9", b"HOME=x", b"incomplete"), "unverified-job-environment"),
    (None, "missing-job-environment"),
])
def test_environment_is_job_bound_and_does_not_export_values(raw, status):
    verdict = environment_verdict("9", raw)
    assert verdict["status"] == status
    if raw is not None:
        assert verdict["sha256"] == hashlib.sha256(raw).hexdigest()
    assert "/home/a.so" not in repr(verdict)


def test_same_boot_catalogs_do_not_overwrite_conflicting_observations():
    obj = dict(status="verified", kind="site-library", object=[8, 1, 23], ctime_ns=40)
    inventories = merge_inventories([dict(host="n", boot="b", objects={"x": obj}),
                                     dict(host="n", boot="b", objects={"x": dict(obj, kind="outside-library")})])
    row = dict(host="n", boot="b", earliest=50, complete=True, opens=[dict(object=[8, 1, 23])])
    assert generation_guard(row, inventories)["status"] == "conflicting-object-classification"
    assert generation_guard(dict(row, boot="other"), inventories)["status"] == "missing-host-inventory"


def test_proc_observation_is_redacted_and_separate_from_job_check(tmp_path):
    from src.ambit.isc_launcher_guard import launcher_environment
    proc = tmp_path / "44"
    proc.mkdir()
    (proc / "environ").write_bytes(b"SECRET=hidden\0LD_AUDIT=private-path\0LD_PRELOAD=\0")
    result = launcher_environment(proc)
    assert result["fields"]["LD_AUDIT"] == {"present": True, "nonempty": True}
    assert result["fields"]["LD_PRELOAD"] == {"present": True, "nonempty": False}
    assert result["fields"]["LD_LIBRARY_PATH"] == {"present": False, "nonempty": False}
    assert not any(key in repr(result) for key in ("SECRET", "hidden", "private-path"))
    assert environment_verdict("9", None)["status"] == "missing-job-environment"
    (proc / "environ").write_bytes(b"LD_AUDIT=truncated")
    assert launcher_environment(proc)["status"] == "unavailable"


def test_missing_untrusted_and_mismatched_environment_files(tmp_path, monkeypatch):
    from src.ambit import isc_campaign_call_witness
    from src.ambit.isc_launcher_guard import sealed_environment
    name = "operator/job-environment/9.env-vars"
    path = tmp_path/name
    path.parent.mkdir(parents=True)
    raw = sacct("9", b"HOME=x")
    files = {name: {"sha256": hashlib.sha256(raw).hexdigest()}}
    monkeypatch.setattr(isc_campaign_call_witness, "private_path", lambda _: None)
    assert sealed_environment(tmp_path, files, "9")["status"] == "missing-job-environment"
    path.write_bytes(raw)
    assert sealed_environment(tmp_path, files, "9")["status"] == "pass"
    path.write_bytes(sacct("9", b"HOME=z"))
    assert sealed_environment(tmp_path, files, "9")["status"] == "unverified-job-environment"
    def reject(_):
        raise PermissionError
    monkeypatch.setattr(isc_campaign_call_witness, "private_path", reject)
    assert sealed_environment(tmp_path, files, "9")["status"] == "untrusted-job-environment"


def test_other_job_cannot_remove_a_possible_creator_when_its_environment_is_unknown():
    from src.ambit.isc_launcher_binding import prospective_allocation
    from src.ambit.isc_launcher_guard import environment_verified_exclusions
    images = [dict(id=k, host="n", boot="b", uid=7, sid=3, filename="/usr/bin/srun") for k in ("A","B")]
    def decision(proof, environments):
        verified = environment_verified_exclusions({"B": proof}, environments)
        return prospective_allocation("1", ("n","b",3), 7, images, verified, ["A"],
                                      complete=True, guards={"A":"pass","B":"pass"})["status"]
    clean = {"status": "pass"}
    assert decision({"2"}, {"1":clean}) == "ambiguous"
    assert decision({"2"}, {"1":clean,"2":{"status":"loader-environment"}}) == "ambiguous"
    assert decision({"2"}, {"1":clean,"2":clean}) == "unique"
    assert decision({"2","3"}, {"1":clean,"2":clean}) == "ambiguous"
