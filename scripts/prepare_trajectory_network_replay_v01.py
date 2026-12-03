"""Export scientific-rank network records from a rebuilt LAMMPS campaign."""

import argparse
from hashlib import sha256
from pathlib import Path

from src.ambit.seeded_heat_replay import read
from src.ambit.trajectory_rank_evidence import NETWORK_STREAMS, endpoint, loss_examples, publish_network, replay_trial, summarize

__all__ = ["NETWORK_STREAMS", "endpoint", "loss_examples", "replay_trial", "summarize"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rebuild", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    evidence = args.rebuild / "evidence"
    lock = evidence / "campaign-lock.json"
    if sha256(lock.read_bytes()).hexdigest() != args.manifest_sha256:
        raise ValueError("campaign lock differs")
    campaign = read(lock)
    study = campaign["workflows"]["trajectory"]
    trials = read(args.rebuild / "workflows/trajectory/table/manifest.json")["trials"]
    publish_network(evidence, study, campaign["sealed"], args.manifest_sha256, trials, args.out)
