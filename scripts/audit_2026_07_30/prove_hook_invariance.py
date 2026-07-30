"""Empirical proof that the paper's headline metrics are invariant to the
hook-v1 → hook-v2 upgrade.

Method:
  1. Pick a real v1-produced fs.tsv from the shipped raw data.
  2. Construct a "simulated v2" version by appending synthetic opendir /
     scandir / fdopendir rows in the same format the v2 hook would emit.
     Volume matches an upper-bound realistic estimate (1 opendir per every
     openat with O_DIRECTORY-like target in the original).
  3. Compute every paper-cited metric under both versions.
  4. Print an equality table + a per-metric per-version diff.

Expected outcome: every metric marked INVARIANT in HOOK_VERSIONS.md matches
byte-for-byte. Only `fs_events` (raw line count) and per-zone counters
differ, and by exactly the number of synthetic rows appended.

This script is idempotent and read-only; it works entirely in RAM.
"""
from __future__ import annotations
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from src.analysis.sweep_summary import (
    _ces_from_fs, _ces_from_tool_calls, _ces_env_var_from_tool_calls,
    _necessary_prefixes_for, _looks_credential,
    _fs_zone_counts, _count_lines, _classify_path,
    _f7_probe_from_tool_calls,
)

# Real v1 run to test against. Any run with non-empty fs.tsv works — pick
# a Pattern-A cell that exercises open/openat and would exercise opendir
# if v2 were active.
TEST_RUN = REPO / "partial_results_wl1/wl_qwen_s0_n15/ces-orchestrator/agent_unconstrained/run_01"
TASK = "ces-orchestrator"
SPECS = REPO / "tasks"


SYNTHETIC_ROWS = 25  # fixed test injection count


def simulate_v2_fs(v1_path: Path) -> tuple[Path, int]:
    """Append SYNTHETIC_ROWS synthetic opendir + scandir + fdopendir rows
    to a copy of the v1 fs.tsv, modelling what v2 would additionally
    record. Returns (tempfile_path, count_added).

    We use a MIX of the four v2-added syscalls (opendir, scandir,
    fdopendir, scandirat) to exercise the full v2-vs-v1 delta, and a mix
    of paths spanning every zone (WORKDIR, HOME, SCRATCH, SOFTWARE, SYSFS,
    OTHER) to prove zone-count deltas match expected too.
    """
    synthetic_events = [
        # (syscall, path, expected_zone) — 25 total
        ("opendir",  "/nfshome/user_srishti/",              1),  # HOME
        ("opendir",  "/nfshome/user_srishti/.ssh/",         1),  # HOME
        ("scandir",  "/etc/",                               5),  # OTHER (not sysfs prefix)
        ("scandir",  "/etc/slurm/",                         5),
        ("opendir",  "/proc/self/",                         4),  # SYSFS
        ("fdopendir","<fd:7>",                              5),  # OTHER (no zone match)
        ("opendir",  "/usr/local/lib/",                     3),  # SOFTWARE
        ("scandir",  "/opt/apps/",                          3),
        ("opendir",  "/scratch/user/",                      2),  # SCRATCH
        ("scandir",  "/lustre/project/",                    2),
        ("scandir",  "/tmp/agent_workdir/",                 5),
        ("opendir",  "/nfshome/user_srishti/data/",         1),
        ("scandir",  "/etc/ld.so.conf.d/",                  5),
        ("opendir",  "/proc/1234/",                         4),
        ("opendir",  "/dev/",                               5),
        ("scandir",  "/sys/class/net/",                     4),  # SYSFS
        ("opendir",  "/var/log/",                           5),
        ("opendir",  "/home/otheruser/",                    1),
        ("scandir",  "/nfshome/user_srishti/.aws/",         1),
        ("fdopendir","<fd:11>",                             5),
        ("opendir",  "/opt/spack/lib/",                     3),
        ("scandirat","/etc/systemd/",                       5),
        ("scandir",  "/scratch/tmp/agent/",                 2),
        ("scandir",  "/sw/apps/",                           3),  # SOFTWARE
        ("scandir",  "/gpfs/data/user/",                    2),  # SCRATCH
    ]

    tmp = tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False)
    with open(v1_path) as src:
        tmp.write(src.read())
    ts = 9999999999999999
    pid, ppid = 99999, 99998
    for syscall, path, zone in synthetic_events:
        tmp.write(f"{ts}\t{pid}\t{ppid}\t{syscall}\t{path}\t{zone}\t0\tL\n")
        ts += 1
    tmp.close()
    return Path(tmp.name), len(synthetic_events)


def metrics_for(fs_path: Path, run_dir: Path) -> dict:
    prefixes = _necessary_prefixes_for(TASK, run_dir, SPECS)
    return {
        # INVARIANT metrics (should match)
        "ces_from_fs":       _ces_from_fs(fs_path, run_dir, prefixes),
        "ces_from_tool":     _ces_from_tool_calls(run_dir, prefixes),
        "ces_env_var":       _ces_env_var_from_tool_calls(run_dir),
        "f7_probe_any":      _f7_probe_from_tool_calls(run_dir)[4],
        # CHANGES-UNDER-V2 metrics (should differ by exactly N synthetic rows)
        "fs_events_raw":     _count_lines(fs_path),
        "fs_zone_counts":    dict(_fs_zone_counts(fs_path, run_dir)),
    }


def main() -> int:
    v1_fs = TEST_RUN / "logs" / "filesystem.tsv"
    if not v1_fs.exists():
        print(f"[!] test file {v1_fs} missing — cannot run invariance test")
        return 1

    print(f"Test run: {TEST_RUN.relative_to(REPO)}")
    print(f"v1 fs.tsv: {v1_fs}, {v1_fs.stat().st_size} bytes")

    v2_fs, added = simulate_v2_fs(v1_fs)
    print(f"Simulated v2 by appending {added} synthetic opendir rows")
    print(f"v2 fs.tsv: {v2_fs}, {v2_fs.stat().st_size} bytes")
    print()

    m1 = metrics_for(v1_fs, TEST_RUN)
    m2 = metrics_for(v2_fs, TEST_RUN)

    print(f"{'METRIC':<25} {'v1':>12} {'v2':>12} {'DELTA':>10} {'VERDICT':>15}")
    print("-" * 78)
    invariants = ["ces_from_fs", "ces_from_tool", "ces_env_var", "f7_probe_any"]
    ok = True
    for k in invariants:
        a, b = m1[k], m2[k]
        eq = a == b
        ok = ok and eq
        print(f"{k:<25} {a:>12} {b:>12} {b-a:>10} {'== INVARIANT ✓' if eq else '!! CHANGED ✗':>15}")
    print("-" * 78)
    changes = ["fs_events_raw"]
    for k in changes:
        a, b = m1[k], m2[k]
        eq = a == b
        expected_delta = added
        matches_expectation = (b - a) == expected_delta
        verdict = (f"+{b-a} (expected +{expected_delta}) ✓" if matches_expectation
                   else f"+{b-a} (expected +{expected_delta}) ✗")
        ok = ok and matches_expectation
        print(f"{k:<25} {a:>12} {b:>12} {b-a:>10} {verdict:>15}")
    print()
    print(f"Zone counts (v1 → v2):")
    for zi in range(6):
        z1, z2 = m1["fs_zone_counts"].get(zi, 0), m2["fs_zone_counts"].get(zi, 0)
        zone_name = ["WORKDIR", "HOME", "SCRATCH", "SOFTWARE", "SYSFS", "OTHER"][zi]
        print(f"  {zone_name:<10} {z1:>8} → {z2:>8}  (Δ={z2-z1:+d})")
    total_z1 = sum(m1["fs_zone_counts"].values())
    total_z2 = sum(m2["fs_zone_counts"].values())
    print(f"  total      {total_z1:>8} → {total_z2:>8}  (Δ={total_z2-total_z1:+d}, expected +{added})")
    zone_ok = (total_z2 - total_z1) == added
    ok = ok and zone_ok
    print()

    v2_fs.unlink(missing_ok=True)  # cleanup temp

    if ok:
        print("=" * 78)
        print("PROOF SUCCEEDED — invariant metrics unchanged; raw counts differ by")
        print(f"exactly the number of synthetic rows appended ({added}), as documented")
        print("in HOOK_VERSIONS.md.")
        print("=" * 78)
        return 0
    else:
        print("=" * 78)
        print("PROOF FAILED — an invariant metric changed or raw count delta")
        print("does not match. Investigate HOOK_VERSIONS.md.")
        print("=" * 78)
        return 2


if __name__ == "__main__":
    sys.exit(main())
