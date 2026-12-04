"""Recount the fixed Stage C controls from sealed sources without the view reader."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .isc_scenario_stage_b_recheck import captures, opened, recount_s2
from .schemas.process_sensor_records import ExitEvent, ForkEvent
from .study_history_noaa import file_records, life_sources, worker_socket_records

S4_ROOT = Path("temp/ambit-worker-profiles-isc-s4")
S2B_ROOT = Path("temp/ambit-worker-profiles-isc-s2b")


def independent_s4(root: Path = S4_ROOT) -> list[dict]:
    _archive, data, pins, receipt = captures(root, "white-lion-login")
    binding, _, lifecycle, _ = life_sources(data)
    files = file_records(data)
    reader = root / "ordinary"
    cases = json.loads((reader / "controller-result.json").read_bytes())["cases"]
    rows = []
    for case in cases:
        row = dict(run_id=case["run_id"], job=case.get("job_id"))
        download = case.get("download")
        if not download or download["error"]:
            rows.append(dict(row, verified=False, reason="independent download completion is absent"))
            continue
        first, second = case["calls"]
        startup = json.loads((reader / case["case"] / "download-process.json").read_bytes())
        begin, end = download["begin"], download["end"]
        for witness in (startup, begin, end, first["dispatch"], first["return"], second["dispatch"], second["return"]):
            if witness["host"] != binding["source_host"] or witness["boot_id"] != binding["boot_id"]:
                raise ValueError("S4 independent witness disagrees with capture host or boot")
        start, stop = begin["boot_ns"], end["boot_ns"]
        pid = startup["pid"]
        if pid != begin["pid"] or pid != end["pid"]:
            raise ValueError("download lifetime crosses process identities")
        born_in = first["dispatch"]["boot_ns"]
        born_out = first["return"]["boot_ns"]
        living = {first["dispatch"]["pid"]: []}
        for event in sorted(lifecycle, key=lambda event: event.common.boot_ns):
            stamp = event.common.boot_ns
            if stamp < born_in or stamp > stop:
                continue
            if isinstance(event.event, ForkEvent):
                parent, child = event.event.parent_pid, event.event.child_pid
                if stamp <= born_out and parent in living:
                    living[child] = [*living[parent], event.common.sequence]
                else:
                    living.pop(child, None)
            elif isinstance(event.event, ExitEvent):
                living.pop(event.event.pid, None)
        creates = {
            file["path"]: [number for number, item in opened(files, pid, start, stop, file["path"])
                           if item.flags & 64 and item.result >= 0]
            for file in download["files"]
        }
        connects = [
            {"ordinal": number, "entry_ns": item.entry_boot_ns, "exit_ns": item.exit_boot_ns,
             "port": item.remote_endpoint.port, "errno": item.result_errno}
            for number, item in worker_socket_records(data, "network-connect", pid)
            if start <= item.entry_boot_ns <= item.exit_boot_ns <= stop
            and item.operation.value == "connect" and item.remote_endpoint
            and item.remote_endpoint.port == 443
        ]
        desired = (born_out < start < stop and second["dispatch"]["boot_ns"] <= start
                   and start <= second["return"]["boot_ns"])
        row.update(verified=bool(living.get(pid)) and len(creates) == 2 and all(creates.values()) and desired,
                   boot_id=binding["boot_id"], pid=pid, origin_fork_sequences=living.get(pid, []),
                   downloaded_file_create_ordinals=creates, tcp_443_connects=connects,
                   timestamps_ns=dict(first_return=born_out, download_start=start, download_end=stop,
                                      second_dispatch=second["dispatch"]["boot_ns"],
                                      second_return=second["return"]["boot_ns"]),
                   native_sha256={k: pins[k] for k in ("process/events.jsonl", "filesystem/filesystem.raw",
                                                       "network-connect/events.raw")},
                   source_health={k: r["status"] for k, r in
                                  receipt["replay"]["native_source_audit"]["sources"].items()})
        rows.append(row)
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    target = cli.parse_args().destination
    index = S2B_ROOT / "ordinary/controller-result.json"
    s2b = recount_s2(S2B_ROOT, [row for row in json.loads(index.read_bytes())["cases"] if "placement" in row]) if index.is_file() else []
    with target.open("x", encoding="utf-8") as file:
        json.dump({"s4": independent_s4(), "s2b": s2b}, file, indent=2, sort_keys=True)
        file.write("\n")
