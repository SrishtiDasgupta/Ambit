"""Preserve the independent run exports and verify restored Slurm files."""
from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil

HOSTS = {"white-lion-mgmt", "white-lion-login", "white-lion-node-small",
         *(f"white-lion-node{number}" for number in range(1, 17))}


def collect(run: Path, gate: Path, tag: str, where: Path) -> dict:
    where.mkdir(parents=True, exist_ok=True)
    for path in sorted(run.iterdir()):
        if path.is_file() and path.name not in ("controller-success.jsonl",) and (
            path.name.endswith((".json", ".tar.gz", ".txt")) or path.name.endswith(".log")
        ):
            target = where / path.name
            if path.name.endswith(".log"):
                target = target.with_suffix(".log.gz")
                target.write_bytes(gzip.compress(path.read_bytes(), mtime=0))
            else:
                shutil.copyfile(path, target)
    for leaf in ("proxy", "login-capture"):
        if (run / leaf).is_dir():
            shutil.copytree(run / leaf, where / leaf, dirs_exist_ok=True)
    for path in sorted(gate.glob(f"{tag}-gates-*.json")):
        shutil.copyfile(path, where / path.name)
    slurm = {}
    for host in sorted(HOSTS):
        row = {}
        for stage, leaf in (("original", f"{tag}-enable-{host}.json"),
                            ("active", f"{tag}-restore-{host}.json"),
                            ("restored", f"{tag}restored-inspect-{host}.json")):
            path = gate / leaf
            if path.is_file():
                shutil.copyfile(path, where / path.name)
                note = json.loads(path.read_bytes())
                row[stage] = dict(sha256=note["sha256"], prolog_flags=note["settings"]["PrologFlags"])
        row["verified_restore"] = bool(row.get("original") and row["original"] == row.get("restored"))
        slurm[host] = row
    summary = dict(slurm=slurm, verified_restoration=all(row["verified_restore"] for row in slurm.values()))
    (where / "slurm-restoration.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
    pins = {path.relative_to(where).as_posix(): {
        "bytes": path.stat().st_size, "sha256": sha256(path.read_bytes()).hexdigest()}
        for path in sorted(where.rglob("*")) if path.is_file() and path.name != "receipt.json"}
    receipt = dict(tag=tag, verified_restoration=summary["verified_restoration"], source=str(run), outputs=pins)
    (where / "receipt.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    return receipt


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("run", type=Path)
    cli.add_argument("gate", type=Path)
    cli.add_argument("tag")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    facts = collect(args.run, args.gate, args.tag, args.output)
    print(json.dumps({key: value for key, value in facts.items() if key != "outputs"}))
