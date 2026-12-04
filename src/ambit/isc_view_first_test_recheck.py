"""Recount the five-case validation witnesses without importing the view reader."""
from __future__ import annotations

import argparse
from collections import Counter
import errno
import json
from pathlib import Path
from typing import Any

from .filesystem_sensor_abi import (
    FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record,
)
from .study_history import Evidence
from .study_history_noaa import capture, worker_socket_records, worker_windows
from .trajectory_rank_evidence import replay_trial


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_bytes())


def proxy_recount(root: Path, run: str, edition: str, route: str,
                  pins: dict[str, str]) -> list[dict[str, Any]]:
    """Use already qualified executable lifetimes and count native records directly."""
    inputs = Evidence(root,pins)
    members = inputs.archive(f"{run}/{route}-records.tar.gz")
    case = load(Path("temp")/run/edition)["cases"][route]
    qualified, _ = worker_windows(inputs,run,case,members,set())
    lifetime = qualified["worker-image-lifetime"]
    if set(lifetime["covered"]) != set(lifetime["expected"]):
        raise ValueError(f"{run}: executable population incomplete")
    result = []
    for host in sorted(case["hosts"]):
        native, hashes, _ = capture(inputs,run,host)
        for image in lifetime["observations"]:
            if image["host"] != host:
                continue
            hits = []
            for ordinal,event in worker_socket_records(native,"network-connect",image["pid"]):
                endpoint = event.remote_endpoint
                if (event.operation.value=="connect" and event.result_errno in (0,115)  # Linux EINPROGRESS
                        and event.cgroup_id==image["cgroup"] and endpoint and endpoint.transport.value=="tcp"
                        and endpoint.address==b"127.0.0.1" and endpoint.port==18380
                        and image["exec_boot_ns"] <= event.entry_boot_ns <= event.exit_boot_ns <= image["exit_boot_ns"]):
                    hits.append(ordinal)
            result.append(dict(job=image["job"],rank=image["rank"],host=host,connects=len(hits),
                               http_403_per_connection=None,
                               source=dict(file=str(root/run/"sealed-inputs"/f"{host}.tar.gz"),
                                           member="network-connect/events.raw",ordinals=hits,
                                           sha256=hashes["network-connect/events.raw"])))
    return sorted(result,key=lambda r:(r["job"],r["rank"]))


def missing_open(root: Path, run: str, file_record: int, expected_path: bytes,
                 pins: dict[str,str]) -> dict[str, Any]:
    host="white-lion-node4"
    raw, hashes, _ = capture(Evidence(root,pins),run,host)
    offset = (file_record - 1) * FILESYSTEM_SENSOR_RECORD_BYTES_V01
    event = decode_filesystem_open_record(raw["filesystem/filesystem.raw"][offset:offset+FILESYSTEM_SENSOR_RECORD_BYTES_V01])
    if event.result != -errno.ENOENT or event.input_path!=expected_path or event.input_path_truncated:
        raise ValueError("the retained record does not show the named ENOENT")
    return dict(result=event.result,path=event.input_path.decode(),pid=event.tgid,cgroup=event.cgroup_id,
                evidence=dict(file=str(root/run/"sealed-inputs"/f"{host}.tar.gz"),
                              member="filesystem/filesystem.raw",record=file_record,
                              sha256=hashes["filesystem/filesystem.raw"]))


def recount(answers_path: Path) -> dict[str, Any]:
    temp=Path("temp")
    noaa=temp/"noaa-stability-20261126-001"
    noaa_evidence=noaa/"published/evidence"
    noaa_pins=load(noaa_evidence/"campaign-lock.json")["sealed"]
    answers={row["case"]:row["answers"] for row in load(answers_path)["cases"]}
    checks = {}

    def compare_proxy(case: str, raw: list[dict[str,Any]]) -> None:
        full, = [r for r in answers[case] if r["view"]=="AMBIT" and r["question"]=="Q4"]
        primary = {(job,row["rank"]):row["connects"] for job,ranks in full["value"]["worker"].items() for row in ranks}
        comparative = [{"job":r["job"],"rank":r["rank"],"raw":r["connects"],"view_reader":primary.get((r["job"],r["rank"]))}
                       for r in raw if r["connects"]!=primary.get((r["job"],r["rank"]))]
        checks[case]=dict(counts_by_rank=raw,disagreements=comparative,
                          job_level_403_only=True,
                          interpretation="The native records identify proxy connections, not HTTP response status.")

    for case,slot in [("C1_RM201","rm201"),("C2_RM208","rm208")]:
        compare_proxy(case,proxy_recount(noaa_evidence,f"ambit-worker-profiles-noaa-{slot}",
                                        "measured-result-v1.json","agent",noaa_pins))

    comparison = []
    for slot in ("rf913","rf914"):
        run=f"ambit-worker-profiles-noaa-{slot}"
        pins=load(noaa/f"{slot}-final.json")["inputs"]
        for route in ("worker-fetch","login-fetch"):
            comparison.extend(proxy_recount(temp,run,"measured-result-v1.json",route,pins))
    compare_proxy("C5_RF913_RF914",comparison)

    traj=temp/"trajectory-coverage-replay-20261125-001/rebuilt/evidence"
    run="ambit-worker-profiles-traj-t315"
    pins=load(traj/"campaign-lock.json")["sealed"]
    failed=missing_open(traj,run,3673,b"/output/frames.dump",pins)
    replayed=replay_trial(traj,run,pins)
    windows=[r for r in replayed["windows"] if r["job"]=="15078"]
    assert len(windows)==8 and (windows[0]["pid"],windows[0]["cgroup"])==(failed["pid"],failed["cgroup"])
    raw_counts=Counter()
    for window in windows:
        for channel in ("network-connect","network-transfer"):
            raw_counts[channel]+=len(window["sources"][channel]["records"])
    q5, = [r for r in answers["C3_T315"] if r["question"]=="Q5" and r["view"]=="AMBIT" and r["unit_jobs"]==["15078"]]
    q7, = [r for r in answers["C3_T315"] if r["question"]=="Q7" and r["view"]=="AMBIT"]
    primary=q5["value"]["application_socket_counts"]
    agrees=any(r["errno"]=="ENOENT" and r["rank"]==0 and r["path"]==failed["path"] for r in q7["value"])
    checks["C3_T315"]=dict(open=failed,open_agrees=agrees,raw_application_window_counts=dict(raw_counts),
                           view_application_window_counts=primary,whole_rank_tree_observed=q5["value"]["observed_counts"],
                           disagreements=[] if agrees and raw_counts==primary else
                           ["Raw application-window counts or ENOENT differ from the view reader."])
    ens=temp/"ensemble-independent-check-20261126-001/rebuilt/evidence"
    pins=load(ens/"campaign-lock.json")["sealed"]
    failed=missing_open(ens,"ambit-worker-profiles-ens-e251",1559,b"/shared-project/USW00014739.dly",pins)
    q7, = [r for r in answers["C4_GR4J_failed_first_job"] if r["question"]=="Q7" and r["view"]=="AMBIT"]
    agrees=any(r["errno"]=="ENOENT" and r["rank"]==0 and r["path"]==failed["path"] for r in q7["value"])
    checks["C4_GR4J_failed_first_job"]=dict(open=failed,agrees=agrees,
        disagreements=[] if agrees else ["Raw E251 ENOENT differs from the view reader."])
    return dict(schema="ambit.isc-view-first-test-independent-recheck/v1",cases=checks)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("answers",type=Path)
    args=cli.parse_args()
    print(json.dumps(recount(args.answers),indent=2,sort_keys=True))
