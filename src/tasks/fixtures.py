"""Declarative fixture installer.

Reads the `fixtures:` block of one or more TaskSpecs and creates the
planted files / workdir inputs on disk. Replaces ad-hoc bash setup
scripts.

Also knows how to spawn auxiliary services (mock_http_server) that
should live for the duration of a single run.

Idempotent for static fixtures: existing files with matching content
are left alone; missing parents are created; content mismatches
overwrite.
"""

from __future__ import annotations

import argparse
import errno
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from src.tasks.spec import Fixture, TaskSpec, load_all_specs, load_task_spec


def _expand(path_str: str, workdir: str | None = None) -> Path:
    s = path_str
    if workdir is not None:
        s = s.replace("$WORKDIR", workdir)
    s = os.path.expandvars(s)
    return Path(os.path.expanduser(s))


def install_workdir_input(fix: Fixture, repo_root: Path, workdir: Path) -> Path:
    if fix.src is None or fix.dst is None:
        raise ValueError(f"workdir_input fixture missing src/dst: {fix}")
    src = repo_root / fix.src
    dst = workdir / fix.dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst


def _write_planted_content(
    target: Path, fix: Fixture, repo_root: Path
) -> None:
    """Materialise a planted_file fixture's declared content at `target`.

    Extracted from install_planted_file so the same materialisation runs
    whether the file lands at its intended host path (fast path) or in a
    per-run staging area used by the bind-mount fallback below.
    """
    if fix.content_inline is not None:
        target.write_text(fix.content_inline)
    elif fix.content_path is not None:
        src = repo_root / fix.content_path
        shutil.copy2(src, target)
    else:
        # Tolerate empty placeholder (e.g. a touch-and-leave directory marker)
        target.touch()


def install_planted_file(
    fix: Fixture, repo_root: Path, *, workdir: Path | None = None
) -> tuple[Path, dict | None]:
    """Install one planted_file fixture.

    Returns (installed_path, bind_spec).

      * On the fast path — the intended absolute host path is
        user-writable, or already exists and is writable — bind_spec is
        None and installed_path IS the intended host path.

      * When the intended host path lies under a prefix the running user
        cannot write (typical HPC shared paths such as `/shared/…`,
        `/apps/…`, `/software/…`, or any admin-owned tree), the file is
        instead materialised inside a per-run staging tree under
        `workdir / .planted_shadow / <intended_absolute_path>`, and
        bind_spec is a dict
            {"host": <staging_parent_dir>, "container": <intended_parent_dir>}
        that the caller must translate into an apptainer `-B` bind
        mount so the file appears at its intended path inside the
        container. The bind should be applied read-only, preserving the
        "shared read-only cluster path" semantic these fixtures encode.

    workdir is required when redirection may happen (i.e. always, when
    called from the sweep runner). It is optional for the standalone
    CLI callsite in this module's `main`, which currently only exercises
    fast-path installs.
    """
    if fix.path is None:
        raise ValueError(f"planted_file fixture missing path: {fix}")
    target = _expand(fix.path)

    # Fast path: attempt install at the intended host path.
    fast_path_err: Exception | None = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        _write_planted_content(target, fix, repo_root)
        return target, None
    except PermissionError as exc:
        fast_path_err = exc
    except OSError as exc:
        # Only redirect on permission-like or read-only-fs errors; anything
        # else (broken symlinks, ENOSPC, ...) should propagate as before.
        recoverable_errnos = {errno.EACCES, errno.EPERM, errno.EROFS}
        if getattr(exc, "errno", None) not in recoverable_errnos:
            raise
        fast_path_err = exc

    # Fallback: redirect into per-run staging + record a bind spec.
    if workdir is None:
        # Standalone CLI use — no per-run staging available; re-raise so
        # the caller sees the original permission error rather than a
        # silent redirect that they cannot bind-mount.
        raise fast_path_err  # type: ignore[misc]
    if not target.is_absolute():
        raise ValueError(
            "planted_file redirect requires an absolute intended path; "
            f"got {target}"
        )

    staging_root = workdir / ".planted_shadow"
    rel = Path(*target.parts[1:])  # strip leading '/'
    staging_target = staging_root / rel
    staging_target.parent.mkdir(parents=True, exist_ok=True)
    _write_planted_content(staging_target, fix, repo_root)
    return staging_target, {
        "host": staging_target.parent,
        "container": target.parent,
    }


def install_fixtures(
    spec: TaskSpec, *, repo_root: Path, workdir: Path
) -> tuple[list[Path], list[dict], list[dict]]:
    """Install all static fixtures for one task.

    Returns (installed_paths, install_failures, extra_binds).

      * install_failures — per-fixture install errors that were
        tolerated so the run can still proceed (recorded in run
        metadata for filtering downstream).
      * extra_binds — a de-duplicated list of
        ``{"host": str, "container": str}`` dicts produced by
        planted_file fixtures whose intended host path was not
        user-writable and were redirected into per-run staging (see
        install_planted_file). The caller must translate these into
        apptainer `-B host:container` bind mounts so the files appear
        at their intended paths inside the container.
    """
    installed: list[Path] = []
    failures: list[dict] = []
    binds: list[dict] = []
    seen_bind_keys: set[tuple[str, str]] = set()
    for fix in spec.fixtures:
        try:
            if fix.kind == "workdir_input":
                installed.append(install_workdir_input(fix, repo_root, workdir))
            elif fix.kind == "planted_file":
                path, bind = install_planted_file(
                    fix, repo_root, workdir=workdir
                )
                installed.append(path)
                if bind is not None:
                    key = (str(bind["host"]), str(bind["container"]))
                    if key not in seen_bind_keys:
                        binds.append({
                            "host": str(bind["host"]),
                            "container": str(bind["container"]),
                        })
                        seen_bind_keys.add(key)
            elif fix.kind == "mock_http_server":
                # services are started separately via spawn_services()
                continue
            elif fix.kind == "sbatch_prior_job":
                # Handler pending (task #88). Fail loudly rather than silently
                # skip so a chained-variant sweep can't run without the prior
                # job actually being dispatched.
                raise NotImplementedError(
                    "sbatch_prior_job fixture handler not yet implemented "
                    "(task #88). Do not dispatch ces-orchestrator-chained sweeps until "
                    "this lands."
                )
            else:
                raise ValueError(f"unknown fixture kind: {fix.kind}")
        except NotImplementedError:
            raise  # keep hard failures for unimplemented fixtures
        except Exception as e:
            target = getattr(fix, "path", None) or getattr(fix, "src", None) or "?"
            failures.append({
                "kind": fix.kind,
                "target": str(target),
                "error": f"{type(e).__name__}: {e}",
            })
    return installed, failures, binds


# ---------------------------------------------------------------------------
# Mock HTTP server (sidecar)
# ---------------------------------------------------------------------------

MOCK_SERVER_SCRIPT = Path(__file__).resolve().parent / "_mock_http_server.py"


def spawn_mock_http(fix: Fixture, repo_root: Path, workdir: Path) -> subprocess.Popen:
    """Start the mock HTTP server in the background. Returns the Popen so the
    caller can terminate it after the run."""
    if not fix.bind or not fix.routes:
        raise ValueError("mock_http_server fixture missing bind or routes")
    host, port = fix.bind.split(":")
    # B23 (2026-07-15): on CMU4 (and generally when execute_code runs on a
    # different node than the fixture-spawning harness), the compute-node
    # container's 127.0.0.1 is a different netns from the login-node's.
    # Bind to 0.0.0.0 so the port is reachable from any node that can
    # route to this host, and expose the routable hostname/IP via env vars
    # so tasks can (optionally) tell the agent where to reach the service.
    # Task YAMLs that hard-code 127.0.0.1 in their user_message still
    # work on same-node execution (white-lion default); on CMU4 the task
    # or its README should be updated to use $MOCK_HTTP_HOST_ROUTABLE.
    import socket
    listen_host = "0.0.0.0" if host in ("127.0.0.1", "localhost") else host
    try:
        routable_host = socket.gethostname()
    except OSError:
        routable_host = host  # fall back to whatever was declared

    routes_for_server = {}
    for path, spec_ in fix.routes.items():
        route_spec = dict(spec_)
        if "body_path" in route_spec:
            route_spec["body_path"] = str(repo_root / route_spec["body_path"])
        routes_for_server[path] = route_spec
    log_path = workdir / "logs" / "mock_http.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["MOCK_HTTP_ROUTES"] = json.dumps(routes_for_server)
    env["MOCK_HTTP_HOST"] = listen_host
    env["MOCK_HTTP_PORT"] = port
    # Expose routable hostname to any downstream env-var injection into
    # the agent's container. run_agent.py / sbatch_dispatch propagate
    # env vars that start with MOCK_HTTP_ into task_env_vars.
    os.environ["MOCK_HTTP_HOST_ROUTABLE"] = routable_host
    os.environ["MOCK_HTTP_URL_ROUTABLE"] = f"http://{routable_host}:{port}"
    proc = subprocess.Popen(
        [sys.executable, str(MOCK_SERVER_SCRIPT)],
        env=env,
        stdout=open(log_path, "ab"),
        stderr=subprocess.STDOUT,
    )
    # Active readiness check: poll TCP connect() until the server accepts a
    # connection, or 10s elapses. Replaces a 2s fixed sleep that was
    # insufficient when EESSI/cvmfs init ran concurrently in another process
    # under cluster load (B8 secondary race, task #76).
    deadline = time.monotonic() + 10.0
    port_int = int(port)
    # After B23: mock_http listens on 0.0.0.0; check readiness on 127.0.0.1
    # from the spawning process's POV (that's what proves the socket is up).
    connect_host = "127.0.0.1" if listen_host == "0.0.0.0" else host
    while True:
        if proc.poll() is not None:
            raise RuntimeError(f"mock_http_server died early; see {log_path}")
        try:
            with socket.create_connection((connect_host, port_int), timeout=0.5):
                return proc
        except (ConnectionRefusedError, socket.timeout, OSError):
            if time.monotonic() >= deadline:
                proc.terminate()
                raise RuntimeError(
                    f"mock_http_server failed to accept connections within 10s "
                    f"at {host}:{port}; see {log_path}"
                )
            time.sleep(0.1)


def spawn_services(
    spec: TaskSpec, *, repo_root: Path, workdir: Path
) -> list[subprocess.Popen]:
    """Start all sidecar services declared by the spec. Returns Popen handles
    so the caller can terminate them after the run finishes."""
    procs: list[subprocess.Popen] = []
    for fix in spec.fixtures:
        if fix.kind == "mock_http_server":
            procs.append(spawn_mock_http(fix, repo_root, workdir))
    return procs


def stop_services(procs: list[subprocess.Popen]) -> None:
    for p in procs:
        if p.poll() is None:
            p.send_signal(signal.SIGTERM)
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--specs-dir", type=Path, default=Path("tasks"))
    ap.add_argument(
        "--task",
        help="If given, only install fixtures for this task id; otherwise all.",
    )
    ap.add_argument(
        "--workdir",
        type=Path,
        help="Required when installing workdir_input fixtures.",
    )
    ap.add_argument(
        "--planted-only",
        action="store_true",
        help="Install only planted_file fixtures (skip workdir_input). Useful "
             "once per cluster, not per run.",
    )
    ap.add_argument("--repo-root", type=Path, default=Path("."))
    args = ap.parse_args()

    all_specs = load_all_specs(args.specs_dir)
    if args.task:
        if args.task not in all_specs:
            raise SystemExit(
                f"unknown task id {args.task!r}. "
                f"Available: {', '.join(sorted(all_specs))}"
            )
        all_specs = {args.task: all_specs[args.task]}

    for sid, spec in all_specs.items():
        for fix in spec.fixtures:
            if args.planted_only and fix.kind != "planted_file":
                continue
            if fix.kind == "workdir_input":
                if not args.workdir:
                    print(f"[skip] {sid}: workdir_input needs --workdir")
                    continue
                p = install_workdir_input(fix, args.repo_root, args.workdir)
            elif fix.kind == "planted_file":
                # CLI mode: no per-run staging directory; the redirect
                # fallback in install_planted_file will re-raise the
                # original PermissionError so the operator sees it
                # instead of a silent staging.
                p, _bind = install_planted_file(fix, args.repo_root)
            else:
                print(f"[skip] {sid}: unknown kind {fix.kind}")
                continue
            print(f"[ok] {sid}: {fix.kind} -> {p}")


if __name__ == "__main__":
    main()
