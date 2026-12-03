"""Select the single reproducible NOAA replay and phase audit at closure."""

import argparse
import json
from pathlib import Path

from .common_agent_terminal import save_record
from .noaa_campaign_publication import pin, publish
from .noaa_campaign_result import evaluate


def close(root: Path) -> None:
    bundle = json.loads((root/"bundle.json").read_bytes())
    replay = root/"campaign-result-v1.json"
    regenerated = evaluate(root)
    if json.loads(json.dumps(regenerated)) != json.loads(replay.read_bytes()):
        raise ValueError("the closed campaign result differs from sealed replay")
    selected = {"replay":replay.name, "connection_audit":"closure-analysis-v1/audit.json"}
    phase = publish(root, root/"closure-analysis-v1")
    if not phase["all_recounts_agree"]:
        raise ValueError("sealed scheduler or phase evidence disagrees with attribution")
    names = ("bundle.json","agent-records.tar.gz",*selected.values())
    save_record(root/"campaign-closure-v1.json", dict(schema="ambit.noaa-campaign-closure/v1",
        run_id=root.name, manifest_sha256=bundle["campaign_plan_sha256"],selection=selected,
        sources={name:pin(root/name) for name in names}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run",type=Path)
    close(parser.parse_args().run)
