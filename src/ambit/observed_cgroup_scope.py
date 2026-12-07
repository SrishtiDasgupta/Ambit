"""Identity guard for an explicitly admitted observer cgroup."""
from __future__ import annotations

from pathlib import Path
import re
from uuid import UUID

_ROOT = Path("/sys/fs/cgroup")
_CONTROLLER = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
_JOB = re.compile(r"[1-9][0-9]{0,9}")


def decode_scope(value: object) -> dict:
    """Bind the concrete kernel cgroup identity to one job or controller."""
    if not isinstance(value, dict) or set(value) != {"kind", "subject", "host", "boot_id", "cgroup_id"}:
        raise ValueError("invalid observed cgroup binding")
    kind, subject = value["kind"], value["subject"]
    host, boot, group = (value[k] for k in ("host", "boot_id", "cgroup_id"))
    names = {"controller": _CONTROLLER, "slurm-job": _JOB}
    if (not isinstance(kind, str) or kind not in names or not isinstance(subject, str) or not names[kind].fullmatch(subject)
            or not isinstance(host, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}",host)
            or not isinstance(boot, str) or str(UUID(boot)) != boot
            or type(group) is not int or not 1 <= group < 2**64):
        raise ValueError("invalid observed cgroup identity")
    if kind == "slurm-job" and int(subject) >= 2**32:
        raise ValueError("Slurm job ID exceeds the scheduler field width")
    return dict(value)


def scope_path(binding: object) -> str:
    """Resolve only a private controller or the canonical Slurm job subtree."""
    scope = decode_scope(binding)
    if scope["kind"] == "controller":
        return str(_ROOT / "ambit-observed" / scope["subject"])
    return str(_ROOT / "system.slice/slurmstepd.scope" / ("job_" + scope["subject"]))


def notice_job_filter(binding: object) -> int | None:
    """Return no filter for legacy profiles and deny all notices on a controller."""
    if binding is None:
        return None
    scope = decode_scope(binding)
    return int(scope["subject"]) if scope["kind"] == "slurm-job" else 0


def verify_scope(binding: object, *, path: str, host: str, boot_id: str | None, cgroup_id: int) -> None:
    scope = decode_scope(binding)
    if ((path,host,boot_id,cgroup_id) !=
            (scope_path(scope),scope["host"],scope["boot_id"],scope["cgroup_id"])):
        raise ValueError("observed cgroup does not match the admitted identity")
