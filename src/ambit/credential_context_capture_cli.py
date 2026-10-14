"""CLI for one atomic production credential-context capture."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Sequence

from .credential_context_capture_run import (
    CredentialContextCaptureRunError,
    materialize_credential_context_capture,
)
from .credential_context_linux import (
    CredentialContextLinuxError,
    observe_credential_subject_identity,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-capture-credential-context-v01")
    parser.add_argument("classification_manifest", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--cluster-name", required=True)
    parser.add_argument("--node-name", required=True)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--cgroup-id", type=int)
    parser.add_argument("--snapshot-sequence", type=int, default=1)
    parser.add_argument("--proc-root", type=Path, default=Path("/proc"))
    parser.add_argument("--cgroup-root", type=Path, default=Path("/sys/fs/cgroup"))
    arguments = parser.parse_args(argv)
    try:
        subject = observe_credential_subject_identity(
            pid=arguments.pid if arguments.pid is not None else os.getpid(),
            cgroup_id=arguments.cgroup_id,
            proc_root=arguments.proc_root,
            cgroup_root=arguments.cgroup_root,
        )
        result = materialize_credential_context_capture(
            run_id=arguments.run_id,
            cluster_name=arguments.cluster_name,
            node_name=arguments.node_name,
            snapshot_sequence=arguments.snapshot_sequence,
            subject=subject,
            classification_manifest_path=arguments.classification_manifest,
            destination=arguments.destination,
            proc_root=arguments.proc_root,
        )
    except (
        CredentialContextCaptureRunError,
        CredentialContextLinuxError,
        FileExistsError,
        OSError,
        ValueError,
    ) as exc:
        print(f"ambit-capture-credential-context-v01: {exc}", file=sys.stderr)
        return 65
    print(f"output={result.directory}")
    print(f"run_id={result.snapshot.run_id}")
    print(f"annotations={len(result.snapshot.annotations)}")
    print(f"disposition={result.outcome.disposition.value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
