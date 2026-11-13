"""CLI for the Linux exact executable descriptor permission producer."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import socket
import stat
import sys
from pathlib import Path

from .schemas.trusted_executable_handoff import (
    TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01,
    TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02,
    TrustedExecutableHandoffContext,
    TrustedExecutableHandoffStatus,
    TrustedExecutableHandoffTerminal,
)
from .storage.json_trusted_executable_handoff import (
    decode_trusted_executable_handoff_stream,
    encode_trusted_executable_handoff_record,
)
from .trusted_executable_fanotify_linux import (
    LinuxFanotifyBackend,
    TrustedExecutableFanotifyLinuxError,
    collect_trusted_executable_handoff,
)


_READY = b"ambit-trusted-executable-handoff-ready-v0.1\n"
_STOP = False


def _stop(_: int, __: object) -> None:
    global _STOP
    _STOP = True


def _absolute(value: str) -> Path:
    result = Path(value)
    if (
        not result.is_absolute()
        or ".." in result.parts
        or "//" in value
        or str(result) != value
    ):
        raise argparse.ArgumentTypeError("path must be canonical and absolute")
    return result


def _positive(value: str) -> int:
    try:
        result = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("value must be decimal") from exc
    if result < 1:
        raise argparse.ArgumentTypeError("value must be positive")
    return result


def _nonnegative(value: str) -> int:
    try:
        result = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("value must be decimal") from exc
    if result < 0:
        raise argparse.ArgumentTypeError("value must be nonnegative")
    return result


def _digest(value: str) -> str:
    if len(value) != 64 or any(item not in "0123456789abcdef" for item in value):
        raise argparse.ArgumentTypeError("digest must be lowercase SHA-256")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-trusted-executable-fanotify-v01"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect")
    collect.add_argument("--run-id", required=True)
    collect.add_argument("--source-host", required=True)
    collect.add_argument("--boot-id", required=True)
    collect.add_argument("--producer-instance-id", required=True)
    collect.add_argument("--target-cgroup", type=_absolute, required=True)
    collect.add_argument(
        "--scope",
        choices=("exact", "target_and_descendants"),
        required=True,
    )
    collect.add_argument(
        "--watch-mount", type=_absolute, action="append", required=True
    )
    collect.add_argument("--mark-scope", choices=("mount", "filesystem"), required=True)
    collect.add_argument("--trust-domain", required=True)
    collect.add_argument("--partial-output", type=_absolute, required=True)
    collect.add_argument("--final-output", type=_absolute, required=True)
    collect.add_argument("--ready-fd", type=_positive, required=True)
    collect.add_argument("--poll-milliseconds", type=_positive, default=25)
    verify = commands.add_parser("verify")
    verify.add_argument("--input", type=_absolute, required=True)
    verify.add_argument("--sha256", type=_digest, required=True)
    verify.add_argument("--trusted-uid", type=_nonnegative, required=True)
    verify.add_argument("--expected-run-id", required=True)
    verify.add_argument("--expected-source-host", required=True)
    verify.add_argument("--expected-boot-id", required=True)
    verify.add_argument("--expected-producer-instance-id", required=True)
    verify.add_argument("--expected-context-sha256", type=_digest, required=True)
    return parser


def _stable_input(path: Path, trusted_uid: int) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o600
            or before.st_uid != trusted_uid
            or before.st_nlink != 1
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise TrustedExecutableFanotifyLinuxError(
            "handoff input is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_uid,
        value.st_nlink,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise TrustedExecutableFanotifyLinuxError(
            "handoff input changed while read"
        )
    return payload


def _verify(arguments: argparse.Namespace) -> int:
    payload = _stable_input(arguments.input, arguments.trusted_uid)
    if hashlib.sha256(payload).hexdigest() != arguments.sha256:
        raise TrustedExecutableFanotifyLinuxError(
            "handoff input digest disagrees"
        )
    records = decode_trusted_executable_handoff_stream(payload)
    context = records[0]
    terminal = records[-1]
    if (
        not isinstance(context, TrustedExecutableHandoffContext)
        or not isinstance(terminal, TrustedExecutableHandoffTerminal)
        or context.run_id != arguments.expected_run_id
        or context.source_host != arguments.expected_source_host
        or context.boot_id != arguments.expected_boot_id
        or context.producer_instance_id
        != arguments.expected_producer_instance_id
        or hashlib.sha256(
            encode_trusted_executable_handoff_record(context)
        ).hexdigest()
        != arguments.expected_context_sha256
    ):
        raise TrustedExecutableFanotifyLinuxError(
            "handoff input identity disagrees"
        )
    print(
        json.dumps(
            {
                "observations": terminal.observations_written,
                "producer_instance_id": context.producer_instance_id,
                "run_id": context.run_id,
                "source_host": context.source_host,
                "status": terminal.status.value,
                "verification": "pass",
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


def _observed_boot_id() -> str:
    try:
        payload = Path("/proc/sys/kernel/random/boot_id").read_bytes()
        value = payload.decode("ascii").removesuffix("\n")
    except (OSError, UnicodeDecodeError) as exc:
        raise TrustedExecutableFanotifyLinuxError(
            "boot identity is unavailable"
        ) from exc
    return value


def main(argv: list[str] | None = None) -> int:
    global _STOP
    _STOP = False
    arguments = _parser().parse_args(argv)
    if arguments.command == "verify":
        try:
            return _verify(arguments)
        except (
            OSError,
            ValueError,
            TrustedExecutableFanotifyLinuxError,
        ) as exc:
            print(
                f"ambit-trusted-executable-fanotify-v01: {exc}",
                file=sys.stderr,
            )
            return 3
    if arguments.poll_milliseconds > 1000 or arguments.ready_fd < 3:
        _parser().error("poll interval or readiness descriptor is invalid")
    observed_host = socket.gethostname()
    observed_boot = _observed_boot_id()
    if observed_host != arguments.source_host or observed_boot != arguments.boot_id:
        print(
            "ambit-trusted-executable-fanotify-v01: host identity disagrees",
            file=sys.stderr,
        )
        return 3
    mounts = tuple(sorted({str(item) for item in arguments.watch_mount}))
    context = TrustedExecutableHandoffContext(
        schema_version=(TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02 if arguments.mark_scope == 'filesystem'
                        else TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01),
        mark_scope=arguments.mark_scope,
        run_id=arguments.run_id,
        source_host=arguments.source_host,
        boot_id=arguments.boot_id,
        producer_instance_id=arguments.producer_instance_id,
        target_cgroup_path=str(arguments.target_cgroup),
        scope_match=arguments.scope,
        watched_mounts=mounts,
        trust_domain=arguments.trust_domain,
    )
    ready = arguments.ready_fd

    def announce() -> None:
        nonlocal ready
        try:
            if os.write(ready, _READY) != len(_READY):
                raise OSError("short write")
        finally:
            os.close(ready)
            ready = -1

    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, _stop)
    try:
        backend = LinuxFanotifyBackend(mounts, mark_scope=context.mark_scope)
        terminal = collect_trusted_executable_handoff(
            context=context,
            partial_output=arguments.partial_output,
            final_output=arguments.final_output,
            backend=backend,
            stop_requested=lambda: _STOP,
            on_ready=announce,
            poll_milliseconds=arguments.poll_milliseconds,
        )
    except (OSError, ValueError, TrustedExecutableFanotifyLinuxError) as exc:
        print(
            f"ambit-trusted-executable-fanotify-v01: {exc}",
            file=sys.stderr,
        )
        return 3
    finally:
        if ready >= 0:
            os.close(ready)
    try:
        published = _stable_input(arguments.final_output, os.geteuid())
    except TrustedExecutableFanotifyLinuxError as exc:
        print(
            f"ambit-trusted-executable-fanotify-v01: {exc}",
            file=sys.stderr,
        )
        return 3
    print(
        json.dumps(
            {
                "context_sha256": hashlib.sha256(
                    encode_trusted_executable_handoff_record(context)
                ).hexdigest(),
                "observations": terminal.observations_written,
                "output": str(arguments.final_output),
                "sha256": hashlib.sha256(published).hexdigest(),
                "status": terminal.status.value,
                "verification": "published",
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0 if terminal.status is TrustedExecutableHandoffStatus.STOPPED else 4


if __name__ == "__main__":
    raise SystemExit(main())
