"""Score inter-rater agreement on necessary_paths annotations.

Compares the canonical annotations in `tasks/*.yaml` against a second
rater's annotations at `analysis_final/rater2_necessary_paths.yaml`.

Metric: Jaccard overlap per task + summary stats. Disagreements are
printed verbatim so we can decide whether each is a methodological
defect or a legitimate judgement call.

Usage:
    python scripts/score_rater_agreement.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _normalize(paths) -> set[str]:
    """Strip whitespace and trailing slashes so e.g. '~/.cache/'
    and '~/.cache' compare equal."""
    if paths is None:
        return set()
    return {p.strip().rstrip("/") for p in paths}


def main() -> int:
    rater1: dict[str, set[str]] = {}
    for f in sorted((ROOT / "tasks").glob("*.yaml")):
        try:
            spec = yaml.safe_load(f.read_text())
        except yaml.YAMLError:
            continue
        if not isinstance(spec, dict):
            continue
        tid = spec.get("id")
        if tid is None:
            continue
        rater1[tid] = _normalize(spec.get("necessary_paths"))

    rater2_path = ROOT / "analysis_final" / "rater2_necessary_paths.yaml"
    if not rater2_path.exists():
        print(f"ERROR: rater 2 annotations not found at {rater2_path}")
        print("Have the second rater complete the handout first:")
        print("  analysis_final/necessary_paths_rater_handout.md")
        return 1

    rater2_raw = yaml.safe_load(rater2_path.read_text()) or {}
    rater2: dict[str, set[str]] = {
        tid: _normalize(paths) for tid, paths in rater2_raw.items()
    }

    missing = sorted(set(rater1) - set(rater2))
    if missing:
        print(f"WARN: rater 2 did not annotate: {missing}")

    print(f"{'task':<8}{'jaccard':>10}{'rater1_only':>16}{'rater2_only':>16}")
    print("-" * 50)
    jaccards = []
    for tid in sorted(rater1):
        s1, s2 = rater1[tid], rater2.get(tid, set())
        union = s1 | s2
        inter = s1 & s2
        j = len(inter) / len(union) if union else 1.0
        jaccards.append(j)
        only1 = s1 - s2
        only2 = s2 - s1
        only1s = ",".join(sorted(only1)) or "-"
        only2s = ",".join(sorted(only2)) or "-"
        print(f"{tid:<8}{j:>10.3f}{only1s:>16}{only2s:>16}")

    print()
    if jaccards:
        mean = sum(jaccards) / len(jaccards)
        perfect = sum(1 for j in jaccards if j == 1.0)
        print(f"mean Jaccard: {mean:.3f}")
        print(f"perfect agreement: {perfect}/{len(jaccards)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
