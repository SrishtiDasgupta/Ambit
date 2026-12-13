"""Resolve a witnessed open against an operator-pinned NFSv4 mount and digest sidecar."""
import ipaddress
import json
import os
import re
from pathlib import Path
import struct

POLICY = "nfs-open-handles-v1"
SIDECAR = "filesystem/nfs-handles.bin"
DOMAIN = "filesystem/nfs-domain.json"
RECORD = struct.Struct("<QQQQQIIHH32s4x")


def mount_domain(fd: int, host: str, boot: str) -> dict:
    """The supervisor retains fd until detach, pinning this exact mount and superblock."""
    mount = next(int(line.split()[1]) for line in Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines()
                 if line.startswith("mnt_id:"))
    prefix, suffix = next(line.split(" - ", 1) for line in Path("/proc/self/mountinfo").read_text().splitlines()
                          if int(line.split()[0]) == mount)
    kind, source, opts = suffix.split()
    server, sep, export = source.rpartition(":/")
    address = next((opt[5:] for opt in opts.split(",") if opt.startswith("addr=")), None)
    if kind != "nfs4" or not sep or str(ipaddress.ip_address(server.strip("[]"))) != address:
        raise ValueError("NFS identity requires an NFSv4 export with a verified numeric server address")
    device = os.fstat(fd).st_dev
    pair = [os.major(device), os.minor(device)]
    if prefix.split()[2] != ":".join(map(str,pair)):
        raise ValueError("Pinned mount and descriptor device differ")
    # Holding the descriptor keeps this superblock (and its local device number)
    # alive through detach. Container bind mounts can have different mount IDs.
    volumes = [line.split() for line in Path("/proc/fs/nfsfs/volumes").read_text().splitlines()[1:]]
    matches = [v for v in volumes if len(v)==6 and v[0]=="v4" and v[3]==prefix.split()[2]]
    if len(matches)!=1:
        raise ValueError("Pinned NFS superblock does not have a unique volume record")
    _, endpoint, port, _, fsid, _ = matches[0]
    if str(ipaddress.ip_address(bytes.fromhex(endpoint)))!=address or not re.fullmatch(r"[a-fA-F0-9]+:[a-fA-F0-9]+",fsid):
        raise ValueError("NFS volume and mount identity disagree")
    return dict(port=int(port,16), fsid=fsid.lower(), schema=POLICY, host=host, boot=boot, server=address, export="/"+export,
                namespace=os.stat("/proc/self/ns/mnt").st_ino, mount=mount, device=pair)


def handle_index(data, host: str, filesystem_rows: list) -> dict:
    """Join only in the same sealed host/boot/scope, at the exact native open."""
    selected = POLICY in json.loads(data.get("capture-profile.json", b"{}"))
    if not selected:
        if SIDECAR in data or DOMAIN in data:
            raise ValueError("Unselected NFS identity extension")
        return {}
    if DOMAIN not in data or SIDECAR not in data:
        raise ValueError("Incomplete NFS identity extension")
    domain = json.loads(data[DOMAIN])
    binding = json.loads(data["capture-binding.json"])
    if (domain["schema"] != POLICY or domain["host"] != host or domain["boot"] != binding["boot_id"]
            or not domain["export"].startswith("/") or not 0 < domain["port"] <= 65535
            or not re.fullmatch(r"[0-9a-f]+:[0-9a-f]+",domain["fsid"])
            or str(ipaddress.ip_address(domain["server"])) != domain["server"]):
        raise ValueError("NFS domain scope mismatch")
    device = tuple(domain["device"])
    native = {}
    for number, row in filesystem_rows:
        if row.object_enriched and (row.device_major,row.device_minor)==device:
            key = row.pid, row.entry_boot_ns, row.inode, row.mount_namespace_inode, row.mount_id
            if key in native:
                raise ValueError("Ambiguous native open identity")
            native[key] = (number, row.result)
    raw = data[SIDECAR]
    if len(raw) % RECORD.size:
        raise ValueError("Incomplete NFS handle frame")
    identities = {}
    for ordinal, frame in enumerate(RECORD.iter_unpack(raw), 1):
        entry, major, minor, inode, ns, mount, pid, status, size, digest = frame
        valid_payload = 0 < size <= 128 if status == 1 else size == 0 and not any(digest)
        if status not in (1, 2, 3, 4) or not valid_payload:
            raise ValueError("Invalid NFS handle status or length")
        if (major,minor) != device:
            continue
        match = native.pop((pid,entry,inode,ns,mount), None)
        if match is None:
            raise ValueError("NFS handle has no unique native open")
        number, result = match
        if status==1 and result>=0:
            identity = (domain["server"], domain["port"], domain["fsid"], size, digest.hex())
            identities[number] = (identity, ordinal)
    if native:
        raise ValueError("Pinned NFS mount has an open without a handle disposition")
    return identities


def open_identities(replay, filesystem_rows: list) -> dict:
    """Retain the digest and both sealed evidence locators for each verified open."""
    index = handle_index(replay.members, replay.host, filesystem_rows)
    return {number: (identity, [replay.evidence(SIDECAR, ordinal=ordinal), replay.evidence(DOMAIN)])
            for number, (identity, ordinal) in index.items()}
