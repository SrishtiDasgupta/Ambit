"""Reproduce the exact-byte delivery check on both fixed scientific controls."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from .isc_scenario_stage_b_recheck import captures

ROLES = ("process", "success", "filesystem", "network-connect", "network-dns", "network-transfer")


def compare() -> dict:
    rows = []
    with TemporaryDirectory() as work:
        binary = Path(work) / "delivery-witness"
        subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-pedantic",
                        "src/ambit/isc_perf_delivery_replay.c", "-o", binary], check=True)
        for label in ("noaa-rf914", "traj-t001", "isc-s3-e1"):
            root = Path("temp/ambit-worker-profiles-" + label)
            supplemental = label == "isc-s3-e1"
            hosts = ("white-lion-login",) if supplemental else ("white-lion-login", *(f"white-lion-node{n}" for n in range(4,8)))
            for host in hosts:
                archive, data, pins, receipt = captures(root, host)
                recorded = json.loads(data["capture-storage-report.json"])["streams"]
                for role in (("success",) if supplemental else ROLES):
                    width = recorded[role]["record_bytes"]
                    name = "events.jsonl" if width is None else "filesystem.raw" if role == "filesystem" else "events.raw"
                    member = f"{role}/{name}"
                    raw = data[member]
                    if supplemental and not any(json.loads(line).get("record_kind") == "sbatch_stdout" for line in raw.splitlines()):
                        raise ValueError("the E1 supplement lacks a submission ID record")
                    digests = {}
                    for mode in ("direct", "batched"):
                        result = subprocess.run([binary, mode, str(width or 0)], input=raw,
                                                stdout=subprocess.PIPE, check=True)
                        if result.stdout != raw:
                            raise ValueError(f"{archive}/{member} changed in {mode} delivery")
                        digests[mode] = sha256(result.stdout).hexdigest()
                    rows.append(dict(control=label, host=host, channel=role, member=member,
                        archive=str(archive), archive_sha256=receipt["archive"]["sha256"],
                        input_sha256=pins[member], bytes=len(raw), records=raw.count(b"\n") if width is None else len(raw)//width,
                        output_sha256=digests))
    return dict(boundary="same sealed serialized input supplied to both delivery writers", streams=rows,
                byte_identical=True)


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2))
