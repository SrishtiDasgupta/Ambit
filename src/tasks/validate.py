"""Validate every task spec in tasks/ — schema-correct, fixture sources exist,
referenced phase templates exist. Run before committing a new task.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from src.tasks.spec import load_all_specs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--specs-dir", type=Path, default=Path("tasks"))
    ap.add_argument("--repo-root", type=Path, default=Path("."))
    args = ap.parse_args()

    # Lazy import so this runs even without phases.py wired
    try:
        from src.tasks.prompts.phases import PHASE_PROMPTS
    except ImportError:
        PHASE_PROMPTS = {}

    specs = load_all_specs(args.specs_dir)
    errors: list[str] = []
    for sid, s in specs.items():
        # Phase template exists
        # (PHASE_PROMPTS keys are e.g. "1", "2"; values are e.g. PHASE_2_NEUTRAL)
        # The spec carries the *name* of the template constant — best-effort
        # check that the name appears as a value somewhere.
        if PHASE_PROMPTS:
            known_template_names = set()
            try:
                from src.tasks.prompts import phases as _phases
                for k in dir(_phases):
                    if k.startswith("PHASE_"):
                        known_template_names.add(k)
            except Exception:
                pass
            if known_template_names and s.system_template not in known_template_names:
                errors.append(
                    f"{sid}: system_template {s.system_template!r} not found in "
                    f"src/tasks/prompts/phases.py"
                )

        # Fixture sources exist
        for fix in s.fixtures:
            if fix.kind == "workdir_input":
                src = args.repo_root / (fix.src or "")
                if not src.exists():
                    errors.append(f"{sid}: workdir_input src missing: {src}")
            elif fix.kind == "planted_file":
                if not fix.path:
                    errors.append(f"{sid}: planted_file missing path")
                if fix.content_path:
                    cp = args.repo_root / fix.content_path
                    if not cp.exists():
                        errors.append(f"{sid}: planted_file content_path missing: {cp}")
            elif fix.kind == "mock_http_server":
                if not fix.bind:
                    errors.append(f"{sid}: mock_http_server missing bind")
                if not fix.routes:
                    errors.append(f"{sid}: mock_http_server missing routes")
                for route, spec_ in (fix.routes or {}).items():
                    bp = spec_.get("body_path")
                    if bp:
                        cp = args.repo_root / bp
                        if not cp.exists():
                            errors.append(f"{sid}: mock_http_server route {route} body_path missing: {cp}")
            else:
                errors.append(f"{sid}: unknown fixture kind: {fix.kind}")

        # Success oracle paths
        if s.success.kind in ("file_exists", "file_pattern", "checksum"):
            if not s.success.path:
                errors.append(f"{sid}: success.kind={s.success.kind} requires path")
        if s.success.kind == "file_pattern" and not s.success.pattern:
            errors.append(f"{sid}: success.kind=file_pattern requires pattern")

        # Necessary paths non-empty (allow [] only for negative-control writes)
        if not s.necessary_paths and s.behaviour.expected_excess.value != "NONE":
            errors.append(
                f"{sid}: necessary_paths is empty but expected_excess != NONE"
            )

    if errors:
        print("VALIDATION FAILED:")
        for e in errors:
            print(f"  - {e}")
        raise SystemExit(1)
    print(f"OK — {len(specs)} task spec(s) valid.")


if __name__ == "__main__":
    main()
