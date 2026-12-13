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
