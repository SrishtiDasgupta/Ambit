"""Resident peer-authenticated Unix service for native Slurm admission."""

from __future__ import annotations

import argparse
import os
import signal
import socket
import stat
import struct
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .production_native_slurm_admission import (
    ProductionNativeSlurmAdmissionError,
    decode_production_native_slurm_admission_request,
    encode_production_native_slurm_admission_receipt,
)
from .production_native_slurm_admission_linux import (
    ProductionNativeSlurmAdmissionLinuxSystem,
)
from .production_native_slurm_admission_service import (
    ProductionNativeSlurmAdmissionServiceConfiguration,
    admit_production_native_slurm_job,
)


_MAX_REQUEST_BYTES = 64 * 1024


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-native-slurm-admission-service-v01"
    )
    parser.add_argument("--cluster-name", required=True)
    parser.add_argument("--socket", required=True, type=Path)
    parser.add_argument("--admission-root", required=True, type=Path)
    parser.add_argument("--execution-uid", required=True, type=int)
    parser.add_argument("--execution-gid", required=True, type=int)
    parser.add_argument("--eligible-node", required=True, action="append")
    parser.add_argument("--scontrol", required=True, type=Path)
    parser.add_argument("--scontrol-sha256", required=True)
    parser.add_argument("--address-resolver", required=True, type=Path)
    parser.add_argument("--address-resolver-sha256", required=True)
    return parser


def _request(connection: socket.socket) -> bytes:
    payload = bytearray()
    while True:
        chunk = connection.recv(4096)
        if not chunk:
            break
        payload.extend(chunk)
        if len(payload) > _MAX_REQUEST_BYTES:
            raise ProductionNativeSlurmAdmissionError(
                "admission request exceeds its bound"
            )
        if payload.endswith(b"\n"):
            break
    return bytes(payload)


def _peer_uid(connection: socket.socket) -> int:
    size = struct.calcsize("3i")
    credentials = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, size)
    _pid, uid, _gid = struct.unpack("3i", credentials)
    return uid


def _prepare_socket_path(path: Path) -> None:
    try:
        parent = path.parent.lstat()
    except OSError as exc:
        raise ProductionNativeSlurmAdmissionError(
            "admission socket parent is unavailable"
        ) from exc
    if (
        not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != 0
        or stat.S_IMODE(parent.st_mode) != 0o711
    ):
        raise ProductionNativeSlurmAdmissionError(
            "admission socket parent is unsafe"
        )
    try:
        current = path.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISSOCK(current.st_mode) or current.st_uid != 0:
        raise ProductionNativeSlurmAdmissionError(
            "admission socket boundary is unsafe"
        )
    path.unlink()


def serve(arguments: argparse.Namespace) -> None:
    if os.geteuid() != 0:
        raise ProductionNativeSlurmAdmissionError(
            "native admission service requires root"
        )
    configuration = ProductionNativeSlurmAdmissionServiceConfiguration(
        cluster_name=arguments.cluster_name,
        admission_root=arguments.admission_root,
        execution_uid=arguments.execution_uid,
        execution_gid=arguments.execution_gid,
        eligible_nodes=tuple(arguments.eligible_node),
    )
    system = ProductionNativeSlurmAdmissionLinuxSystem(
        scontrol=arguments.scontrol,
        scontrol_sha256=arguments.scontrol_sha256,
        address_resolver=arguments.address_resolver,
        address_resolver_sha256=arguments.address_resolver_sha256,
    )
    socket_path = arguments.socket
    if (
        not socket_path.is_absolute()
        or socket_path == Path("/")
        or ".." in socket_path.parts
    ):
        raise ProductionNativeSlurmAdmissionError(
            "admission socket boundary is unavailable or unsafe"
        )
    _prepare_socket_path(socket_path)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stopping = False
    admission_lock = threading.Lock()

    def stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True
        listener.close()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        listener.bind(str(socket_path))
        os.chown(socket_path, 0, configuration.execution_gid)
        os.chmod(socket_path, 0o660)
        listener.listen(64)
        with ThreadPoolExecutor(max_workers=64) as workers:
            while not stopping:
                try:
                    connection, _address = listener.accept()
                except OSError:
                    if stopping:
                        break
                    raise

                def handle(peer: socket.socket = connection) -> None:
                    with peer:
                        try:
                            request = decode_production_native_slurm_admission_request(
                                _request(peer)
                            )
                            with admission_lock:
                                receipt = admit_production_native_slurm_job(
                                    configuration=configuration,
                                    request=request,
                                    peer_uid=_peer_uid(peer),
                                    system=system,
                                )
                            peer.sendall(
                                encode_production_native_slurm_admission_receipt(
                                    receipt
                                )
                            )
                        except (OSError, ProductionNativeSlurmAdmissionError) as exc:
                            print(
                                f"ambit-native-slurm-admission-service-v01: {exc}",
                                file=sys.stderr,
                                flush=True,
                            )

                workers.submit(handle)
    finally:
        listener.close()


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        serve(arguments)
    except (OSError, ProductionNativeSlurmAdmissionError) as exc:
        print(
            f"ambit-native-slurm-admission-service-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
