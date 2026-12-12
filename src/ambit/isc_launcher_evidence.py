"""Collect host-local launcher evidence from a sealed capture and receiver journal."""
import json
from pathlib import Path
import re
import socket
import tarfile

from .isc_campaign_call_witness import private_path
from .isc_launcher_object_catalog import inspect_site_object
from .isc_launcher_replay import generations
from .isc_scope_replay_source import pin, read_transport


def collect(archive: Path, journal: Path, project: Path, *, pretrial: dict | None = None) -> dict:
    """Bind each catalog to the host, boot and source transport inspected."""
    private_path(archive)
    host = socket.gethostname()
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    digest = pin(archive.read_bytes())
    inventories = []
    paths = set()
    opened = set()
    with tarfile.open(archive) as source:
        scopes = {}
        for member in source:
            match = re.fullmatch(r"(?:(job-[0-9]+)/)?(launcher-config.json|replay/success/events.jsonl)", member.name)
            if not match:
                continue
            directory, kind = match.groups()
            entries = scopes.setdefault(directory or "", {})
            if kind in entries or not member.isfile():
                raise ValueError("Invalid launcher evidence member")
            entries[kind] = member
        for directory, entries in scopes.items():
            if "replay/success/events.jsonl" not in entries:
                raise ValueError("Missing sealed launcher scope")
            replay = read_transport(archive, expected_host=host, expected_job=directory[4:] or None,
                                    expected_transport_sha256=digest, directory=directory)
            if json.loads(replay.members["capture-binding.json"])["boot_id"] != boot:
                raise ValueError("Host rebooted before object inspection")
            if "launcher-config.json" in entries:
                config = json.load(source.extractfile(entries["launcher-config.json"]))
                if (config["host"], config["boot"]) != (host, boot):
                    raise ValueError("Launcher configuration scope mismatch")
                inventories.append(config)
            for image in generations(replay):
                paths.update(op["path"] for op in image["opens"] if op["path"])
                opened.update(tuple(op["object"]) for op in image["opens"] if op["object"])
    if pretrial is not None and (pretrial["host"], pretrial["boot"]) == (host, boot):
        # Even a truncated pathname can supply an exact object. Reinspect the
        # operator's earlier canonical name and let the guard verify both samples.
        paths.update(path for path, stamp in pretrial["files"].items() if tuple(stamp[:3]) in opened)
    objects = {path: inspect_site_object(path, shared_project=project) for path in sorted(paths)}
    inventories.append(dict(host=host, boot=boot, objects=objects))
    private_path(journal)
    raw = journal.read_bytes()
    receipts = [json.loads(line) for line in raw.splitlines()]
    if any((row.get("host"), row.get("boot")) != (host, boot) for row in receipts):
        raise ValueError("Receiver journal scope mismatch")
    return dict(host=host, boot=boot, archive_sha256=digest, receipt_sha256=pin(raw),
                inventories=inventories, receipts=receipts)
