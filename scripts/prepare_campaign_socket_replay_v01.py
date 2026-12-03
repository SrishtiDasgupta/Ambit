"""Recount known socket operations from sealed campaign-format evidence."""

import argparse
import base64
import json
from pathlib import Path
import subprocess
import sys

from src.ambit.campaign_observer_release import select
from src.ambit.common_agent_terminal import save_record
from src.ambit.noaa_fixed_b_qualification import pin
from src.ambit.worker_profile_replay import _socket_records_for_pids, _verified_members


def recount(root: Path, reader: Path) -> dict:
    plan = json.loads((root / "plan.json").read_bytes())
    instrument = select(root.parent, plan)
    if instrument is None or plan["purpose"] != "observer-calibration":
        raise ValueError("expected dedicated campaign calibration")
    reader_pin = pin(reader)
    if reader_pin != instrument["artifacts"]["runtime.pyz"]:
        raise ValueError("packaged reader differs from the frozen observer")
    hosts = {}
    for host, expected in instrument["hosts"].items():
        base = root / "sealed-inputs" / host
        receipt = json.loads(base.with_suffix(".json").read_bytes())
        raw, pins = _verified_members(base.with_suffix(".tar.gz"), receipt, root.name.removeprefix("ambit-"))
        witness_file = root / f"socket-witness-{host}.json"
        witness = json.loads(witness_file.read_bytes())
        binding = json.loads(raw["capture-binding.json"])
        restored = json.loads((root / f"observer-restored-{host}.json").read_bytes())
        if ((witness["host"], witness["boot_id"]) != (binding["source_host"], binding["boot_id"])
                or receipt["audit"]["release_id"] != expected["release"]
                or restored["final"]["release"] != expected["previous_release"]
                or restored["rollback"]["restored"] is not True):
            raise ValueError(f"{host}: unbound capture, witness or restoration")
        pids = {row["pid"] for row in witness["actors"]}
        cells, references, health = [], {}, {}
        capture = dict(host=host, boot_id=witness["boot_id"], wire_version=3, build={}, cells=cells)
        for source, channel, name, role in (
            ("connection", "network-connect", "shutdown", "network_connect_shutdown"),
            ("transfer", "network-transfer", "transfer", "network_lifecycle_transfer"),
        ):
            context = json.loads(raw[f"{channel}/context.jsonl"])["payload"]
            profile = json.loads(raw["capture-profile.json"])
            binary = f"ambit-network-{name}-subtree-v01"
            for item in ("bpf", "collector"):
                attr = f"{role}_{item}"
                if profile[attr + "_sha256"] != instrument["artifacts"][attr]:
                    raise ValueError(f"{host}: {attr} differs")
            capture.update(kernel=context["kernel_release"], btf_sha256=context["btf_sha256"])
            capture["build"][binary] = instrument["artifacts"][role + "_collector"]
            path = channel + "/events.raw"
            payload = raw[path]
            indexed = list(_socket_records_for_pids(payload, 352, pids))
            channel_health = receipt["replay"]["native_source_audit"]["sources"][channel]
            health[channel] = channel_health
            for actor in witness["actors"]:
                matched = [i for i, record in indexed if record.pid == actor["pid"]
                           and record.cgroup_id == witness["cgroup_id"]
                           and actor["begin"] <= record.entry_boot_ns <= record.exit_boot_ns <= actor["end"]]
                wire = b"".join(payload[(ordinal-1)*352:ordinal*352] for ordinal in matched)
                cells.append(dict(source=source, kind=actor["kind"], form=actor["form"], actor=actor,
                                  disposition="clean", collector_pid=context["collector_pid"],
                                  cgroup_id=witness["cgroup_id"], cgroup_path=context["target_cgroup_path"],
                                  start_ns=context["started_boot_ns"], start_utc=context["started_at_utc"],
                                  wire=base64.b64encode(wire).decode()))
                references[f"{source}/{actor['kind']}/{actor['form']}"] = dict(path=path, sha256=pins[path], ordinals=matched)
        counts = subprocess.run([sys.executable, "-I", "-B", "-c",
            "import json,runpy,sys; sys.path.insert(0,sys.argv[1]); "
            "print(json.dumps(runpy.run_path(sys.argv[2])['replay_capture'](json.load(sys.stdin))))",
            str(reader.resolve()), "tests/ambit/white_lion_socket_type_control.py"],
            input=json.dumps(capture), check=True, text=True, capture_output=True)
        hosts[host] = dict(counts=json.loads(counts.stdout), sources=references, source_health=health,
                           witness_sha256=pin(witness_file), release=expected["release"])
    return dict(plan_sha256=pin(root / "plan.json"), reader_sha256=reader_pin, observer_release=instrument, hosts=hosts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reader", type=Path, required=True)
    args = parser.parse_args()
    save_record(args.output, recount(args.run, args.reader))
