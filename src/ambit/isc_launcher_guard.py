"""Prospective launcher object checks and Slurm's independent job-environment check."""
from __future__ import annotations

import hashlib
import re
import stat
import shlex
from pathlib import Path

POLICY = "observed-uid-v2"
WRITABLE_POLICY = "observed-uid-v5"
V3_POLICY = "observed-uid-v3"
LOADER_KEYS = {b"LD_PRELOAD", b"LD_AUDIT", b"LD_LIBRARY_PATH"}


def reader_policy(trial: dict) -> str | None:
    """Explicit reader selection is independent of the capture startup flag."""
    if "reader_policy" in trial:
        policy = trial["reader_policy"]
        if policy not in (POLICY, V3_POLICY, "observed-uid-v4", WRITABLE_POLICY) or trial.get("launcher_binding_policy") != POLICY:
            raise ValueError("Unsupported reader policy or capture configuration")
        return policy
    policy = trial.get("launcher_binding_policy")
    if policy not in (None, "observed-uid-v1", POLICY):
        raise ValueError("Unsupported historical launcher binding policy")
    return policy


def environment_verdict(job: str, raw: bytes | None) -> dict:
    """Check complete sacct --env-vars output. Never export environment values."""
    verdict = {"status": "missing-job-environment"}
    if raw is None:
        return verdict
    verdict["sha256"] = hashlib.sha256(raw).hexdigest()
    lines = raw.split(b"\n")
    header = f"Environment used for {job} (must be batch to display)".encode()
    if not job.isascii() or not job.isdecimal() or lines[:2] != [header, b"-" * 80] or lines[-1] != b"":
        return dict(verdict, status="unverified-job-environment")
    body = lines[2:-1]
    if not body or body == [b"NONE"]:
        return verdict
    seen = set()
    overrides = set()
    for line in body:
        key, sep, val = line.partition(b"=")
        if not sep or not re.fullmatch(rb"[A-Za-z_][A-Za-z0-9_]*", key) or key in seen or b"\x00" in line:
            return dict(verdict, status="unverified-job-environment")
        seen.add(key)
        if key in LOADER_KEYS and val:
            overrides.add(key.decode("ascii"))
    return dict(verdict, status="loader-environment" if overrides else "pass", keys=sorted(overrides))


def merge_inventories(inventories: list[dict]) -> dict:
    """Keep distinct observations even when they sampled the same pathname."""
    merged = {}
    for number, item in enumerate(inventories):
        key = item["host"], item["boot"]
        catalog = merged.setdefault(key, dict(host=key[0], boot=key[1], objects={}))
        if "writable_inventory" in item:
            catalog.setdefault("writable_inventories", []).append(item["writable_inventory"])
        if "approved_job_config" in item:
            catalog.setdefault("approved_job_configs", []).append(item["approved_job_config"])
        if "site_prefix_catalog" in item:
            catalog.setdefault("site_prefix_catalogs", []).append(item["site_prefix_catalog"])
        for path, obj in item["objects"].items():
            catalog["objects"][f"{number}:{path}"] = obj
    return merged


def batch_argument_status(row: dict) -> str | None:
    if row["filename"] != "/usr/bin/sbatch":
        return None
    if not row.get("argv"):
        return "missing-or-truncated-launcher-arguments"
    if row.get("script_conflict"):
        return "conflicting-submission-records"
    snapshot = row.get("script_snapshot")
    workdir = row.get("accounting_workdir")
    if snapshot and workdir and snapshot[1] != workdir:
        return "conflicting-submission-records"
    if row.get("submitline"):
        try:
            submitted = shlex.split(row["submitline"])
        except ValueError:
            return "conflicting-submission-records"
        if (not submitted or submitted[0] not in ("sbatch", "/usr/bin/sbatch")
                or submitted[1:] != list(row["argv"][1:])):
            return "conflicting-submission-records"
    return None


def launcher_input(row: dict, *, compact_options: bool = False) -> int | None:
    """Identify a single read-only script open by its launcher, argv and live scheduler snapshot."""
    argv = row.get("argv")
    if not argv:
        return None
    launcher = row["filename"]
    if launcher not in ("/usr/bin/sbatch", "/usr/bin/srun", "/usr/bin/salloc"):
        return None
    args = iter(argv[1:])
    data = []
    positional = None
    value_options = {"-p", "-N", "-n", "-t", "-w", "-A", "-J", "-c", "-D",
                     "--partition", "--nodes", "--ntasks", "--time", "--nodelist",
                     "--account", "--job-name", "--cpus-per-task", "--chdir"}
    for arg in args:
        if arg == "--":
            positional = next(args, None)
            break
        if not arg.startswith("-"):
            positional = arg
            break
        opt, eq, attached = arg.partition("=")
        if opt == "--nodefile" or launcher == "/usr/bin/srun" and opt in ("--input", "-i"):
            operand = attached if eq else next(args, None)
            if not operand:
                return None
            data.append(operand)
        elif opt in value_options:
            if not eq and next(args, None) is None:
                return None
        elif compact_options and len(arg) > 2 and arg[:2] in value_options:
            # Slurm accepts a short value-taking option with its operand attached.
            continue
        elif opt not in {"--parsable", "--wait", "--exclusive", "--overcommit", "--verbose"}:
            return None
    if launcher == "/usr/bin/sbatch":
        if not positional or row.get("script_conflict") or ".." in Path(positional).parts:
            return None
        operand = positional
        script = Path(operand)
        workdir = row.get("accounting_workdir")
        snapshot = row.get("script_snapshot")
        if snapshot:
            command, directory = snapshot
            if not command or not directory or (workdir and directory != workdir):
                return None
            workdir = directory
        if workdir:
            if not Path(workdir).is_absolute():
                return None
            script = Path(workdir) / script
        if snapshot and str(script) != snapshot[0]:
            return None
        if not script.is_absolute():
            # A relative openat with AT_FDCWD witnesses lookup from the launcher's
            # current directory. Never infer that directory from a basename.
            paths = [op["path"] for op in row["opens"] if op.get("dirfd") == -100
                     and op.get("requested") == operand and op.get("path")]
            if len(paths) != 1 or not Path(paths[0]).is_absolute():
                return None
            script = Path(paths[0])
    else:
        if len(data) != 1 or not Path(data[0]).is_absolute():
            return None
        operand = data[0]
        script = Path(operand)
    matches = [op for op in row["opens"] if op.get("path") == str(script)]
    if len(matches) != 1:
        return None
    op = matches[0]
    if (op.get("requested") == operand and not Path(operand).is_absolute()
            and op.get("dirfd", -100) != -100):
        return None
    if (op.get("requested") not in (str(script), operand) or not op.get("object")
            or op.get("flags") not in (0, 0o2000000)):
        return None
    return op["ordinal"]


def writable_location_guard(row: dict, inventory: dict) -> dict:
    """Compare native d_path observations with the pre-launch account access scan."""
    key = row["host"], row["boot"]
    unknown, writable = [], []
    scans = inventory.get("writable_inventories", [])
    namespaces = {op.get("mount_ns") for op in row["opens"]}
    if len(scans) > 1:
        scans = [scan for scan in scans if scan.get("mount_ns") in namespaces]
    scan = scans[0] if len(scans) == 1 else {}
    argument_status = batch_argument_status(row)
    if argument_status:
        status = argument_status
    elif row.get("complete") is not True:
        status = "incomplete-opens"
    elif (tuple(scan.get(k) for k in ("host", "boot", "uid")) != (*key, row["uid"])
          or not 0 < scan.get("captured_boot_ns", 0) < row["start"]
          or not scan.get("mount_ns") or not scan.get("roots")):
        status = "missing-writable-inventory"
    else:
        roots = set(scan["roots"])
        opaque = set(scan["unresolved"])
        operand = launcher_input(row, compact_options=True)
        for op in row["opens"]:
            name = op.get("path")
            if (not name or not op.get("object") or op.get("mount_ns") != scan["mount_ns"]
                    or not name.startswith("/") or str(Path(name)) != name or name.startswith("//")
                    or ".." in Path(name).parts or name.endswith(" (deleted)")):
                unknown.append(op["ordinal"])
                continue
            ancestors = {name, *(str(p) for p in Path(name).parents)}
            if ancestors & opaque:
                unknown.append(op["ordinal"])
            elif ancestors & roots and operand != op["ordinal"]:
                writable.append(op["ordinal"])
        status = "pass"
        if writable:
            status = "user-writable-location"
        elif unknown or not row["opens"]:
            status = "unresolved-open-location"
    return dict(status=status, opens=len(row["opens"]), host=key[0], boot=key[1],
                unknown_ordinals=unknown, outside_ordinals=writable, source=row.get("filesystem_evidence"))


def generation_guard(row: dict, inventories: dict, *, require_site_prefix: bool = False,
                     strict_inputs: bool = False, writable_guard: bool = False) -> dict:
    """Resolved device/inode must classify every successful open in this image."""
    key = row["host"], row["boot"]
    inventory = inventories.get(key, {})
    if writable_guard:
        return writable_location_guard(row, inventory)
    sampled = inventory.get("objects", {})
    earliest = row.get("earliest")
    prefix_catalogs = inventory.get("site_prefix_catalogs", [])
    prefix = prefix_catalogs[0] if len(prefix_catalogs) == 1 else {}
    prefix_before_exec = (type(prefix.get("captured_boot_ns")) is int and type(row.get("start")) is int
                          and 0 < prefix["captured_boot_ns"] < row["start"])
    approved = {tuple(identity) for identity in prefix.get("identities", [])}
    for cfg in inventory.get("approved_job_configs", []):
        if row.get("job") == cfg["job"] and type(earliest) is int and cfg["ctime_ns"] < earliest:
            approved.add(tuple(cfg["object"]))
    classes = {}
    conflicts = set()
    for entry in sampled.values():
        identity = entry.get("object")
        ctime = entry.get("ctime_ns")
        if (entry.get("status") != "verified" or not isinstance(identity, list) or len(identity) != 3
                or not all(type(v) is int and v >= 0 for v in identity) or not identity[2]
                or type(ctime) is not int or ctime <= 0 or type(earliest) is not int or ctime >= earliest):
            continue
        identity = tuple(identity)
        kind = entry.get("kind")
        if identity in classes and classes[identity] != kind:
            conflicts.add(identity)
        classes[identity] = kind
    script = launcher_input(row) if strict_inputs else None
    unknown = []
    outside = []
    for op in row["opens"]:
        identity = tuple(op.get("object") or ())
        kind = classes.get(identity)
        if kind == "outside-library":
            outside.append(op.get("ordinal"))
        elif strict_inputs and op.get("ordinal") == script and (kind == "verified-nonlibrary" or
                row["filename"] == "/usr/bin/sbatch" and kind is None):
            continue
        elif strict_inputs and identity not in approved:
            unknown.append(op.get("ordinal"))
        elif require_site_prefix and kind == "site-library" and identity not in approved:
            unknown.append(op.get("ordinal"))
        elif kind not in ("site-library", "verified-nonlibrary"):
            unknown.append(op.get("ordinal"))
    if (inventory.get("host"), inventory.get("boot")) != key or not earliest:
        status = "missing-host-inventory"
    elif conflicts:
        status = "conflicting-object-classification"
    elif outside:
        status = "outside-library"
    elif row.get("complete") is not True:
        status = "incomplete-opens"
    elif require_site_prefix and not prefix_before_exec:
        status = "missing-pretrial-prefix-catalog"
    elif unknown or not row["opens"]:
        status = "unclassified-open"
    else:
        status = "pass"
    return dict(status=status, opens=len(row["opens"]), host=key[0], boot=key[1],
                unknown_ordinals=unknown, outside_ordinals=outside,
                source=row.get("filesystem_evidence"))


def ownership_guard(row: dict, guard: dict, policy: str | None) -> str:
    """Version three additionally requires a native process-group exit witness."""
    if policy == V3_POLICY and guard["status"] == "pass" and row.get("exit_sequence") is None:
        return "missing-launcher-exit"
    return guard["status"]


def apply_job_environment(job: str, evidence: dict, status: str) -> str:
    """A stored environment is an additional veto only; never promote an unknown edge."""
    return evidence.get(job, {}).get("status", "missing-job-environment") if status == "pass" else status


def sealed_environment(root: Path, files: dict, job: str) -> dict:
    """Read only a job-specific, pinned operator file on a trusted path."""
    from .isc_campaign_call_witness import private_path
    name = f"operator/job-environment/{job}.env-vars"
    verdict = dict(file=name, status="missing-job-environment")
    if not job.isascii() or not job.isdecimal() or name not in files:
        return verdict
    path = root / name
    try:
        private_path(path)
        if not stat.S_ISREG(path.stat().st_mode):
            return dict(verdict, status="unverified-job-environment")
        raw = path.read_bytes()
    except FileNotFoundError:
        return verdict
    except (OSError, ValueError):
        return dict(verdict, status="untrusted-job-environment")
    if hashlib.sha256(raw).hexdigest() != files[name].get("sha256"):
        return dict(verdict, status="unverified-job-environment")
    return dict(environment_verdict(job, raw), file=name)


def launcher_environment(proc: Path) -> dict:
    """Summarize /proc/PID/environ inside the receiver's pidfd/exec checks."""
    result = dict(source="proc-pid-environ", status="unavailable")
    try:
        # Keep a partial observation unknown; never serialize exception text or values.
        with (proc / "environ").open("rb") as stream:
            raw = stream.read((8 << 20) + 1)
    except OSError:
        return result
    if len(raw) > (8 << 20) or (raw and not raw.endswith(b"\0")):
        return result
    fields = {key.decode(): dict(present=False, nonempty=False) for key in sorted(LOADER_KEYS)}
    for entry in raw.split(b"\0")[:-1]:
        name, sep, value = entry.partition(b"=")
        if not sep or not name:
            return result
        if name in LOADER_KEYS:
            field = fields[name.decode()]
            field["present"] = True
            field["nonempty"] |= bool(value)
    return dict(result, status="observed", fields=fields)


def environment_verified_exclusions(proven_jobs: dict, environments: dict) -> dict:
    """A conflicting or vetoed alternative never eliminates a creator candidate."""
    return {image: ids for image, ids in proven_jobs.items()
            if len(ids) == 1 and apply_job_environment(next(iter(ids)), environments, "pass") == "pass"}
