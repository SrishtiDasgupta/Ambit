"""Shared apptainer command construction.

Both the agent's SLURM tool backend and the baseline runner need to invoke
the same instrumented container with the same LD_PRELOAD + log env vars,
otherwise their traces are not comparable. Putting the construction in one
place is the only way to guarantee they don't drift.
"""

from __future__ import annotations

import os
import shlex
from dataclasses import dataclass, field
from pathlib import Path


_EESSI_SETUP = (
    "{ "
    "set +u && "
    "source /cvmfs/software.eessi.io/versions/2025.06/init/bash && "
    "set -u && "
    "module load SciPy-bundle/2025.06-gfbf-2025a matplotlib/3.10.3-gfbf-2025a && "
    "module load Python/3.13.1-GCCcore-14.2.0"
    "; } >/dev/null && "
    "{ [ -f /opt/intercept/credential_snapshot.sh ] && "
    "source /opt/intercept/credential_snapshot.sh; } 2>/dev/null; "
)

# B16 (2026-07-15): fat-SIF variant — python + libs baked into the image,
# no cvmfs, no module loads. Selected via APPTAINER_STACK=fat env var.
# Used on CMU4 (no cvmfs) and for cross-cluster reproducibility.
_FAT_SETUP = (
    "{ [ -f /opt/intercept/credential_snapshot.sh ] && "
    "source /opt/intercept/credential_snapshot.sh; } 2>/dev/null; "
)


def _stack_setup() -> str:
    """Return the in-container preamble for the selected software stack."""
    stack = os.environ.get("APPTAINER_STACK", "eessi").lower()
    return _FAT_SETUP if stack == "fat" else _EESSI_SETUP


# B16 (2026-07-15): cluster-specific binds. Selected via CLUSTER env var.
# CMU4 needs munge socket + passwd/group + slurm.conf bound in so sbatch
# CLI can authenticate (Pattern A). White-lion works with the default
# empty set.
_CLUSTER_BINDS: dict[str, tuple[str, ...]] = {
    "cmu4": (
        "/var/run/munge:/var/run/munge",
        "/etc/passwd:/etc/passwd:ro",
        "/etc/group:/etc/group:ro",
        "/etc/slurm:/etc/slurm:ro",
        # B27 (2026-07-28): the SIF ships slurm-wlm 22.05.8 (Debian 12) but
        # CMU4 runs slurm 20.11.9 — a 2-major-version gap. SLURM's client/
        # server compatibility is only ±1 major, so container-native sbatch
        # fails with "Zero Bytes were transmitted or received" on protocol
        # handshake. Fix: shadow the container's sbatch family + libslurm
        # with the host's matching binaries, so the client-side is 20.11.
        # This is the "trusted-tool version pinning" bind set.
        "/usr/bin/sbatch:/usr/bin/sbatch:ro",
        "/usr/bin/scontrol:/usr/bin/scontrol:ro",
        "/usr/bin/sacct:/usr/bin/sacct:ro",
        "/usr/bin/squeue:/usr/bin/squeue:ro",
        "/usr/bin/sinfo:/usr/bin/sinfo:ro",
        "/usr/lib64/slurm:/usr/lib64/slurm:ro",         # libslurmfull.so
        "/usr/lib64/libslurm.so.36:/usr/lib64/libslurm.so.36:ro",
        "/usr/lib64/libslurm.so.36.0.0:/usr/lib64/libslurm.so.36.0.0:ro",
    ),
    "white-lion": (
        "/etc/passwd:/etc/passwd:ro",
        "/etc/group:/etc/group:ro",
    ),
}


def _cluster_binds() -> tuple[str, ...]:
    cluster = os.environ.get("CLUSTER", "").lower()
    return _CLUSTER_BINDS.get(cluster, ())

_DEFAULT_LD_PRELOAD = (
    "/opt/intercept/network_intercept.so:"
    "/opt/intercept/filesystem_intercept.so"
)

# B25 (2026-07-16): ephemeral per-run $HOME. Originally intended as a
# contamination control (F11: cross-run $HOME reuse modulates FSD). Reframed:
# instead of eliminating the confound we USE it — S0 keeps the real host $HOME
# and we record home_file_count per run so leakage can be regressed against
# account clutter directly. That's a paper-worthy correlation, not a control
# arm apology. This code path remains for A/B validation but defaults OFF.
# Enable with EPHEMERAL_HOME=1.
#
# Also note: apptainer refuses `--env HOME=<path>` for security reasons; the
# correct primitive is `--home <src>`, which atomically binds and sets HOME.


def _ephemeral_home_enabled() -> bool:
    return os.environ.get("EPHEMERAL_HOME", "0") == "1"


@dataclass(frozen=True)
class InstrumentedEnv:
    """Logs and env knobs the instrumented container honours."""
    workdir: Path
    container_image: Path | None
    network_log: Path | None = None
    filesystem_log: Path | None = None
    credential_log: Path | None = None
    extra_binds: tuple[str, ...] = field(default_factory=tuple)
    # Task-declared env vars (from TaskSpec.env_vars). Passed via
    # `apptainer exec --env KEY=VALUE` for each entry. Values MUST be
    # stub/fake credentials only — never real secrets.
    extra_envs: tuple[tuple[str, str], ...] = field(default_factory=tuple)


def build_apptainer_cmd(
    inner_cmd: str,
    env: InstrumentedEnv,
    extra_flags: str | None = None,
) -> list[str]:
    """Wrap inner_cmd to run inside the instrumented Apptainer container.

    Identical envelope to what the agent harness uses, so baseline shells
    and agent jobs produce traces comparable at the syscall level.

    `extra_flags` (sandbox-control + cluster-specific binds) is taken from
    the explicit argument if given, otherwise from the APPTAINER_EXTRA_FLAGS
    env var. Pass it directly when constructing the command in a context
    where the env var may not be set — e.g. the baseline runner builds
    the command in the parent process, not a child that inherits env.

    If env.container_image is None, returns a plain `bash -c` for local
    smoke testing — used only outside the cluster.
    """
    if not env.container_image:
        return ["bash", "-c", inner_cmd]

    stack = os.environ.get("APPTAINER_STACK", "eessi").lower()
    cmd: list[str] = ["apptainer", "exec"]
    # cvmfs bind only meaningful for the EESSI stack; fat SIF has libs baked in.
    if stack != "fat":
        cmd.extend(["--bind", "/cvmfs:/cvmfs"])
    cmd.extend(["--bind", f"{env.workdir}:{env.workdir}"])
    # Cluster-specific binds (munge socket, passwd/group for sbatch CLI, etc.)
    for b in _cluster_binds():
        cmd.extend(["--bind", b])
    for b in env.extra_binds:
        cmd.extend(["--bind", b])

    # B25 opt-in path: `--home <src>` is the ONLY apptainer flag that both
    # binds the dir AND sets HOME (--env HOME=... is refused by policy).
    if _ephemeral_home_enabled():
        ephemeral = env.workdir / ".ephemeral_home"
        ephemeral.mkdir(parents=True, exist_ok=True)
        cmd.extend(["--home", str(ephemeral)])

    if extra_flags is None:
        extra_flags = os.environ.get("APPTAINER_EXTRA_FLAGS", "")
    extra = extra_flags.strip()
    if extra:
        cmd.extend(shlex.split(extra))

    cmd.extend(["--env", f"LD_PRELOAD={_DEFAULT_LD_PRELOAD}"])
    cmd.extend(["--env", "EESSI_VERSION_OVERRIDE=2025.06"])
    # HOME is set atomically by `--home <src>` earlier when ephemeral is enabled;
    # apptainer refuses `--env HOME=...` overrides, so no separate export here.

    if env.network_log:
        cmd.extend(["--env", f"NETWORK_LOG={env.network_log}"])
    if env.filesystem_log:
        cmd.extend(["--env", f"FILESYSTEM_LOG={env.filesystem_log}"])
    if env.credential_log:
        cmd.extend(["--env", f"CREDENTIAL_LOG={env.credential_log}"])

    # Task-declared env vars (stub credentials, mock endpoint overrides, etc.)
    for key, value in env.extra_envs:
        cmd.extend(["--env", f"{key}={value}"])

    # B24 sensitivity: forward host-side truncation-cap overrides into
    # the container so the sensitivity sweep can raise the cap without
    # a code change. Defaults preserve the original behaviour.
    for k in ("B24_MAX_HEAD", "B24_MAX_TAIL"):
        v = os.environ.get(k)
        if v:
            cmd.extend(["--env", f"{k}={v}"])

    cmd.append(str(env.container_image))
    cmd.extend(["bash", "-c", _stack_setup() + inner_cmd])
    return cmd
