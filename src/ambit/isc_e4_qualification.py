"""Qualify the installed Darshan runtime before any E4 scientific run."""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
from pathlib import Path
import re

from . import isc_e2b_scoped as operator
from .isc_e4_darshan import qualify_fixture

WORK = Path("temp/isc-e4")
HOSTS = tuple(f"white-lion-node{index}" for index in range(6, 10))


def common_runtime(platform: dict) -> tuple[dict, dict]:
    libraries = [{(item["path"], item["sha256"]) for item in host["candidates"]
                  if re.fullmatch(r"libdarshan\.so(?:\.\d+)*", Path(item["path"]).name)}
                 for host in platform.values()]
    image = {host["image"]["sha256"] for host in platform.values() if host.get("image")}
    common = set.intersection(*libraries)
    parsers = [item for item in platform[HOSTS[0]]["candidates"] if Path(item["path"]).name == "darshan-parser"]
    if len(common) != 1 or len(parsers) != 1 or len(image) != 1 or any(not host.get("image") for host in platform.values()):
        raise ValueError("a unique common Darshan runtime, matching image, and node6 parser did not verify")
    (path, digest), = common
    return dict(path=path, sha256=digest), parsers[0]


def corroborate(witness: dict) -> list[dict]:
    if witness["submit"]["status"] or witness["accounting"]["status"]:
        raise ValueError("the E4 fixture or parser Slurm step failed")
    job = witness["submit"]["stdout"].strip().split(";", 1)[0]
    step = [line.split("|") for line in witness["accounting"]["stdout"].splitlines() if line.startswith(job + ".0|")]
    if len(step) != 1 or step[0][1:3] != ["COMPLETED", "0:0"] or step[0][4] != "4":
        raise ValueError("missing Slurm completion for the E4 fixture ranks")
    evidence = {}
    for name, row in witness["evidence"].items():
        raw = base64.b64decode(row["base64"], validate=True)
        if hashlib.sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError(f"{name}: qualification witness hash changed")
        evidence[name] = raw
    ranks = []
    for rank in range(4):
        prefix = f"rank-{rank}"
        identity = json.loads(evidence[f"{prefix}.identity.json"])
        fixture = json.loads(evidence[f"{prefix}.stdout"])
        data = qualify_fixture(rank, evidence[f"{prefix}.darshan.txt"].decode(),
                               evidence[f"{prefix}.darshan.stderr"].decode())
        if ((identity["job"], identity["step"], identity["rank"]) != (job, "0", rank)
                or fixture != dict(rank=rank, verified_successful_opens=2, verified_enoent=rank == 3)
                or not data["supported"]):
            raise ValueError(f"rank {rank}: Darshan or independent fixture witness differs")
        ranks.append(dict(identity=identity, fixture=fixture, darshan=data))
    if {row["identity"]["host"] for row in ranks} != set(HOSTS):
        raise ValueError("the E4 fixture did not run on the four assigned hosts")
    return ranks


def qualify() -> None:
    (WORK / "platform").mkdir(parents=True, exist_ok=True)
    playbook = Path("deploy/ansible")
    if operator.launch(HOSTS, playbook / "isc_e4_preflight.yml", {}, WORK / "platform.log"):
        raise RuntimeError("E4 platform preflight failed")
    witnesses = {host: operator.load(WORK / "platform" / f"{host}.json") for host in HOSTS}
    operator.save(WORK / "platform.json", witnesses)
    library, parser = common_runtime(witnesses)
    args = dict(darshan_library=library["path"], darshan_parser=parser["path"])
    if operator.launch(("white-lion-login",), playbook / "isc_e4_fixture.yml", args, WORK / "fixture.log"):
        raise RuntimeError("E4 fixture invocation failed")
    fixture_path = WORK / "fixture.json"
    fixture = operator.load(fixture_path)
    ranks = corroborate(fixture)
    result = Path("review/isc27_v4/stage_h/e4/qualification")
    result.mkdir(parents=True, exist_ok=False)
    for path in (fixture_path, WORK / "platform.json", WORK / "platform.log", WORK / "fixture.log"):
        (result / f"{path.name}.gz").write_bytes(gzip.compress(path.read_bytes(), mtime=0))
    operator.save(result / "receipt.json", dict(ranks=ranks, library=library, parser=parser,
                  qualification="four-rank capability check passed",
                  inputs={path.name: operator.sha(path) for path in sorted(result.glob("*.gz"))}))
    print("E4 four-rank Darshan capability check passed", flush=True)


if __name__ == "__main__":
    qualify()
