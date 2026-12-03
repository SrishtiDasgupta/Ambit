"""Export an independently replayed non-paper seeded-heat agent assignment."""

import argparse
import json
from pathlib import Path

from .attributed_operations import DEFAULT_SPEC, encode, export, publication
from .noaa_campaign_publication import detached_analysis, pin
from .workflow_agent_result import report


def publish(root: Path, replay: Path, destination: Path) -> None:
    result = report(root)
    output = destination.resolve()
    source_root = root.parent.resolve()
    if output.parent != root.resolve():
        raise ValueError("use a fresh verification directory under the heat run")
    if json.loads(encode(result)) != json.loads(replay.read_bytes()):
        raise ValueError("sealed heat evidence no longer reproduces the replay receipt")
    name = str(replay.resolve().relative_to(source_root))
    with publication(destination) as target:
        group = dict(adapter="seeded-heat-agent/v1",plan=f"{root.name}/plan.json",
                     ordinary=f"{root.name}/agent-records.tar.gz",replay=name,
                     hosts={host:f"{root.name}/sealed-inputs/{host}.json"
                            for host in result["outcome"].get("hosts",{})})
        selection = {"schema":"ambit.operation-selection/v1","groups":[group],
                     "sources":{path:pin(source_root/path) for path in
                                (group["plan"],group["ordinary"],name,*group["hosts"].values())}}
        (target/"selection.json").write_bytes(encode(selection))
        export(target/"selection.json",source_root,target/"table",spec_path=DEFAULT_SPEC)
        detached_analysis(source_root,target,DEFAULT_SPEC)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--replay",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    publish(args.root,args.replay,args.output)
