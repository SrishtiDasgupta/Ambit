"""Pin the post-qualification analysis while campaign collection remains unstarted."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PREVIOUS = HERE.parent / "analysis_f25/freeze.json"


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> None:
    freeze = json.loads(PREVIOUS.read_bytes())
    sources = {ROOT / name for name in freeze["sources"]}
    sources.update(ROOT / name for name in (
        "src/ambit/isc_campaign_file_lineage.py",
        "review/isc27_v4/stage_f24/qualification/review_round.py",
        "tests/ambit/test_isc_campaign_file_lineage.py",
    ))
    sources.update(HERE / name for name in ("replay_scenarios.py", "compare_qualification.py"))
    pins = {path.relative_to(ROOT).as_posix(): pin(path) for path in sorted(sources)}
    freeze.update(
        schema="ambit.isc-campaign-natural-shell-analysis-freeze/v4",
        frozen_utc=datetime.now(timezone.utc).isoformat(),
        supersedes_sha256=pin(PREVIOUS),
        analysis_sha256=sha256(json.dumps(pins, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        sources=pins,
        q1_missing_rule="Staged ENOENT, then a connector attempt in the same ranked scope and boot",
        q2_unit="Observed regular file mutation and a subsequent job read attributed to a distinct later call",
        campaign_results_inspected=0,
        campaign_trials_started=0,
        dress_rehearsal_started=False,
        launch_authorized=False,
    )
    output = HERE / "freeze.json"
    with output.open("x") as stream:
        json.dump(freeze, stream, sort_keys=True, indent=2)
        stream.write("\n")
    (HERE / "freeze.sha256").write_text(pin(output) + "  freeze.json\n")


if __name__ == "__main__":
    main()
