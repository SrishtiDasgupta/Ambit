"""Freeze the isolated S4 exit-order amendment against the preceding analysis."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PRIOR = HERE.parent / "scorer_v2/freeze.json"
CHANGED = (
    "src/ambit/isc_campaign_file_lineage.py",
    "src/ambit/isc_campaign_v4_normalize.py",
    "tests/ambit/test_isc_campaign_file_lineage.py",
    "review/isc27_v4/stage_campaign/scorer_v2/replay_scenarios.py",
)


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> None:
    freeze = json.loads(PRIOR.read_bytes())
    for name in CHANGED:
        freeze["sources"][name] = pin(ROOT / name)
    for name, digest in freeze["sources"].items():
        if pin(ROOT / name) != digest:
            raise ValueError(f"{name} differs from the preceding freeze")
    sources = json.dumps(freeze["sources"], sort_keys=True, separators=(",", ":")).encode()
    freeze.update(
        schema="ambit.isc-campaign-natural-shell-analysis-freeze/v5",
        frozen_utc=datetime.now(timezone.utc).isoformat(),
        supersedes_sha256=pin(PRIOR),
        analysis_sha256=sha256(sources).hexdigest(),
        q2_exit_rule="A witnessed writer exit on the same host and boot precedes the uniquely bound sbatch exec.",
        campaign_results_inspected=0,
        campaign_trials_started=0,
        launch_authorized=False,
    )
    output = HERE / "freeze.json"
    with output.open("x") as stream:
        json.dump(freeze, stream, sort_keys=True, indent=2)
        stream.write("\n")
    (HERE / "freeze.sha256").write_text(pin(output) + "  freeze.json\n")


if __name__ == "__main__":
    main()
