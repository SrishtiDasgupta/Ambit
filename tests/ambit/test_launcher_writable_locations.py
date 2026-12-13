from src.ambit.isc_launcher_guard import generation_guard


def check(path, **changes):
    row = dict(host="login", boot="b", uid=42, start=30, complete=True, exit_sequence=4,
               filename="/usr/bin/srun", opens=[dict(ordinal=1, mount_ns=7, path=path, object=[0, 1, 23])])
    row.update(changes)
    scope = dict(host="login", boot="b", uid=42, mount_ns=7, captured_boot_ns=20,
                 roots=["/tmp", "/home/test", "/project", "/var/tmp", "/dev/shm"],
                 unresolved=["/opaque"])
    return generation_guard(row, {("login", "b"): {"writable_inventories": [scope]}},
                            writable_guard=True)["status"]


def test_resolver_and_directory_component_boundary():
    assert check("/run/systemd/resolve/stub-resolv.conf") == "pass"
    assert check("/tmpfiles/config") == "pass"


def test_preloaded_library_and_user_slurm_conf():
    for path in ["/tmp/lib.so", "/project/slurm.conf"]:
        assert check(path) == "user-writable-location"


def test_unknown_paths_and_incomplete_guard():
    for path in [None, "", "/opaque/conf", "/tmp/../etc/conf", "relative"]:
        assert check(path) == "unresolved-open-location"
    assert check("/usr/lib/x", complete=False) == "incomplete-opens"
    assert check("", opens=[dict(ordinal=4, path="/etc/conf", object=[0,1,1], mount_ns=2)]) == "unresolved-open-location"
    assert check("/etc/conf", uid=99) == "missing-writable-inventory"


def test_sbatch_script_is_the_only_exemption():
    args = dict(filename="/usr/bin/sbatch", argv=["sbatch", "run.sh"],
                script_snapshot=["/project/run.sh", "/project"])
    script = dict(ordinal=1, mount_ns=7, path="/project/run.sh", requested="run.sh", object=[0,1,7], flags=0)
    assert check("", opens=[script], **args) == "pass"
    assert check("", opens=[script,dict(script,ordinal=2,path="/tmp/extra.so")], **args) == "user-writable-location"


def test_supervised_namespace_selects_its_own_access_inventory():
    from src.ambit.isc_launcher_guard import writable_location_guard
    scope = dict(host="login", boot="b", uid=42, captured_boot_ns=1,
                 roots=["/tmp"], unresolved=[], mount_ns=7)
    launcher = dict(host="login",boot="b",uid=42,start=2,complete=True,
                    filename="/usr/bin/srun",opens=[dict(ordinal=1,object=[1,2,3],path="/work/config",mount_ns=8)])
    catalog = dict(writable_inventories=[scope,dict(scope,mount_ns=8,roots=["/work"])])
    assert writable_location_guard(launcher,catalog)["status"] == "user-writable-location"
    launcher["opens"][0]["mount_ns"] = 9
    assert writable_location_guard(launcher,catalog)["status"] == "missing-writable-inventory"


def test_access_change_and_namespace_change_stop_pretrial(monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    import pytest
    from src.ambit import isc_writable_roots as inventory

    site = dict(uid=42, roots=["/tmp"], unresolved=["/proc"])
    scan = dict(site, host="login", mount_ns=7)
    profile = {"writable_locations":{"login":site}}
    monkeypatch.setattr(inventory, "inventory", lambda work: scan)
    monkeypatch.setattr(Path, "is_dir", lambda path: True)
    monkeypatch.setattr(inventory.os, "stat", lambda path: SimpleNamespace(st_ino=7))
    assert inventory.verified_scan("test-slot", profile) == scan
    scan["roots"] = ["/tmp","/site"]
    with pytest.raises(ValueError,match="changed outside"):
        inventory.verified_scan("test-slot", profile)
    scan["mount_ns"] = 9
    with pytest.raises(ValueError,match="changed mount namespace"):
        inventory.verified_scan("test-slot", profile)


def test_sbatch_compact_options_from_16888():
    script = "/project/run.sh"
    op = dict(ordinal=9004, mount_ns=7, flags=0, object=[0,50,16915970], requested=script, path=script)
    argv = ["sbatch","--wait","-p","ambit","-N1","-n1","-t","00:02:00","-w","node1","run.sh"]
    assert check("", filename="/usr/bin/sbatch",argv=argv,script_snapshot=[script,"/project"],opens=[op]) == "pass"


def test_unallocated_script_corroboration_and_conflict():
    path = "/project/run.sh"
    op = dict(ordinal=1, mount_ns=7, flags=0, object=[0,50,123], requested=path, path=path, dirfd=-100)
    args = dict(filename="/usr/bin/sbatch", argv=["sbatch","run.sh"], submitline="sbatch run.sh",
                accounting_workdir="/project", opens=[op])
    assert check("", **args) == "pass"
    for change in (dict(argv=None), dict(accounting_workdir="/tmp"), dict(submitline="sbatch other.sh"),
                   dict(script_snapshot=("/tmp/run.sh","/tmp")), dict(script_conflict=True),
                   dict(opens=[op,dict(op,ordinal=2,path="/tmp/lib.so")])):
        assert check("", **(args | change)) != "pass"
    assert check("", **(args | dict(accounting_workdir=None))) != "pass"
    assert check("", **(args | dict(accounting_workdir=None,opens=[dict(op,requested="run.sh")]))) == "pass"
    assert check("", **(args | dict(accounting_workdir=None,opens=[dict(op,requested="run.sh",dirfd=10)]))) != "pass"
