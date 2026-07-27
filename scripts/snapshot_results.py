"""Freeze all local analysis + writing artifacts into an immutable snapshot.

Creates results_snapshot_<gitshortsha>_<YYYYMMDD>/ containing:
  - Every analysis_*/ dir at repo root
  - findings.md, PAPER_SOURCE.md, HANDOFF.md, GPU_MOAT_ANALYSIS.md
  - per_run.csv at repo root (if present)
  - MANIFEST.txt   (SHA256 + size for every file, plus git HEAD + timestamp)
  - README.txt    (what this is, how to verify)

Idempotent: if a snapshot with the same git SHA + date already exists, re-runs
against it, prints a diff, refuses to overwrite unless --force is passed.

Usage:
  python scripts/snapshot_results.py                # create if new, verify if exists
  python scripts/snapshot_results.py --verify-only  # never create, just verify
  python scripts/snapshot_results.py --force        # overwrite existing snapshot

Verify a snapshot later:
  python scripts/snapshot_results.py --verify-only --snapshot <path>
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
from datetime import datetime, timezone

UTC = timezone.utc
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

TOP_LEVEL_FILES = [
    "findings.md",
    "PAPER_SOURCE.md",
    "HANDOFF.md",
    "GPU_MOAT_ANALYSIS.md",
    "per_run.csv",
    "agentic_hpc_security_plan.md",
    "paper_outline.md",
]


def git_short_sha() -> str:
    return subprocess.check_output(
        ["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
        text=True,
    ).strip()


def git_head_full() -> str:
    return subprocess.check_output(
        ["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True,
    ).strip()


def git_dirty() -> str:
    out = subprocess.check_output(
        ["git", "-C", str(REPO), "status", "--porcelain"], text=True,
    )
    return out.strip()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def enumerate_sources() -> list[Path]:
    sources: list[Path] = []
    for d in sorted(REPO.glob("analysis_*")):
        if d.is_dir():
            sources.append(d)
    for name in TOP_LEVEL_FILES:
        p = REPO / name
        if p.exists():
            sources.append(p)
    return sources


def collect_files(sources: list[Path]) -> list[Path]:
    files: list[Path] = []
    for s in sources:
        if s.is_file():
            files.append(s)
        else:
            for p in sorted(s.rglob("*")):
                if p.is_file():
                    files.append(p)
    return files


def build_manifest(files: list[Path], root: Path) -> list[tuple[str, int, str]]:
    entries = []
    for f in files:
        rel = f.relative_to(root)
        entries.append((str(rel), f.stat().st_size, sha256_file(f)))
    return entries


def write_manifest(snapshot: Path, entries: list[tuple[str, int, str]],
                   head: str, dirty: str) -> None:
    lines = [
        f"# Snapshot manifest",
        f"# created_utc: {datetime.now(UTC).isoformat()}",
        f"# git_head:    {head}",
        f"# git_dirty:   {'yes' if dirty else 'no'}",
        f"# n_files:     {len(entries)}",
        f"# format:      <sha256>  <size_bytes>  <relpath>",
        "",
    ]
    for rel, size, digest in entries:
        lines.append(f"{digest}  {size:>12}  {rel}")
    (snapshot / "MANIFEST.txt").write_text("\n".join(lines) + "\n")
    if dirty:
        (snapshot / "DIRTY_WORKING_TREE.txt").write_text(dirty + "\n")


def write_readme(snapshot: Path, head: str) -> None:
    (snapshot / "README.txt").write_text(f"""Frozen results snapshot
=======================

Purpose
-------
Immutable copy of all local analysis CSVs and writing artifacts as of git
{head}. Protects the paper's data from being overwritten by follow-up
experiments (second-model sweep, cross-cluster replication, temp sensitivity,
inter-rater audit).

What's here
-----------
- analysis_*/ dirs: post-processed CSVs from every sweep phase
- findings.md, PAPER_SOURCE.md, HANDOFF.md, GPU_MOAT_ANALYSIS.md: writing state
- per_run.csv (if present at repo root): combined per-run data
- MANIFEST.txt: SHA256 + size for every file in this snapshot

What's NOT here
---------------
Raw per-run logs (fs.tsv, network.tsv, conv.jsonl per run) live on the
cluster, not in this repo. Snapshot the cluster-side experiments/ tree
separately — see snapshot_cluster_checklist.md.

Verify integrity
----------------
  python scripts/snapshot_results.py --verify-only --snapshot <this dir>

Do NOT edit files in this directory. Follow-up work goes in new dirs
(analysis_second_model/, analysis_temp_sensitivity/, etc.) not here.
""")


def read_manifest(snapshot: Path) -> dict[str, tuple[int, str]]:
    m: dict[str, tuple[int, str]] = {}
    for line in (snapshot / "MANIFEST.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        digest, size, rel = line.split(maxsplit=2)
        m[rel] = (int(size), digest)
    return m


def verify(snapshot: Path) -> int:
    manifest = read_manifest(snapshot)
    bad = 0
    missing = 0
    for rel, (size, digest) in manifest.items():
        p = snapshot / rel
        if not p.exists():
            print(f"MISSING: {rel}")
            missing += 1
            continue
        actual_size = p.stat().st_size
        actual_digest = sha256_file(p)
        if actual_size != size:
            print(f"SIZE MISMATCH: {rel}  expected={size} actual={actual_size}")
            bad += 1
        elif actual_digest != digest:
            print(f"HASH MISMATCH: {rel}")
            bad += 1
    n = len(manifest)
    print(f"\nVerified {n - bad - missing}/{n} files "
          f"({bad} corrupt, {missing} missing)")
    return 0 if (bad == 0 and missing == 0) else 1


def create(snapshot: Path, force: bool) -> int:
    if snapshot.exists():
        if not force:
            print(f"Snapshot already exists: {snapshot}")
            print("Verifying instead. Pass --force to overwrite.")
            return verify(snapshot)
        shutil.rmtree(snapshot)

    snapshot.mkdir(parents=True)
    sources = enumerate_sources()
    print(f"Copying {len(sources)} sources into {snapshot}")
    for s in sources:
        dest = snapshot / s.name
        if s.is_dir():
            shutil.copytree(s, dest)
        else:
            shutil.copy2(s, dest)

    files = collect_files([snapshot / s.name for s in sources])
    print(f"Hashing {len(files)} files")
    entries = build_manifest(files, snapshot)
    write_manifest(snapshot, entries, git_head_full(), git_dirty())
    write_readme(snapshot, git_head_full())

    total = sum(size for _, size, _ in entries)
    print(f"\nSnapshot complete: {snapshot}")
    print(f"  {len(entries)} files, {total / 1e6:.1f} MB")
    print(f"  MANIFEST.txt written")
    if git_dirty():
        print(f"  WARNING: working tree was dirty — see DIRTY_WORKING_TREE.txt")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", type=Path, default=None)
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if args.snapshot is None:
        sha = git_short_sha()
        date = datetime.now(UTC).strftime("%Y%m%d")
        args.snapshot = REPO / f"results_snapshot_{sha}_{date}"

    if args.verify_only:
        if not args.snapshot.exists():
            print(f"No snapshot at {args.snapshot}", file=sys.stderr)
            return 2
        return verify(args.snapshot)

    return create(args.snapshot, args.force)


if __name__ == "__main__":
    sys.exit(main())
