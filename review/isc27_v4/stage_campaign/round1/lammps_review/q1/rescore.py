"""Offline Q1 replay. Invoke from the repository root with PYTHONPATH=."""
import argparse
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from src.ambit.isc_campaign_public_inputs import project_declarations, question_units
from src.ambit.isc_campaign_shell_index import call_view, index_groups
from src.ambit.isc_campaign_v4_analysis import score
from src.ambit.isc_campaign_v4_normalize import file_records, read_operations
from src.ambit.isc_scope_replay_source import pin, read_transport


def replay(archive_dir, slot_dir):
    packet = json.loads((slot_dir / "packet.json").read_bytes())
    slot = packet["trial"]
    assert archive_dir.name == "isc-campaign-shell-" + packet["capture_tag"]
    jobs = {j["job"] for j in json.loads((slot_dir / "window.json").read_bytes())["jobs"]}
    assert jobs == set(packet["jobs_submitted"])
    frozen = json.loads((slot_dir / "reader.json").read_bytes())
    assert frozen["mode"] == "operator" and frozen["slot"] == slot
    call_ids = {row["unit"][0] for row in frozen["questions"]["rows"] if row["question"] == "Q3"}
    calls = {}
    rows, scopes, hits = [], [], []
    with TemporaryDirectory() as work:
        root = Path(work)
        manifest = {"files": {}, "shared_filesystem_roots": ["/nfshome"]}
        (root / "project.json").write_bytes((slot_dir / "fixture.json").read_bytes())
        manifest["files"]["project.json"] = {}
        items = project_declarations(root, manifest)
        assert items
        routes = set().union(*(set(routes) for routes in items.values()))
        ops, notices = [], []
        for name, expected in sorted(packet["archive_sha256"].items()):
            path = archive_dir / name
            assert pin(path.read_bytes()) == expected
            host = name.removesuffix("-evidence.tar.gz")
            with tarfile.open(path) as archive:
                if host == "white-lion-login":
                    groups = json.load(archive.extractfile("harness/shell-receipts.json"))
                    index, issues = index_groups(groups)
                    assert set(index) == call_ids and all(k not in call_ids for k, _ in issues)
                    for identifier in call_ids:
                        view = call_view(groups, index[identifier], identifier)
                        calls[identifier] = {key: view[key] for key in ("stdout", "transcript")}
                    continue
                observed = json.load(archive.extractfile("qualification.json"))["observed"]
            for job in observed:
                assert job in jobs
                native = read_transport(path, expected_host=host, expected_job=job,
                                        expected_transport_sha256=expected, directory="job-" + job)
                records, _, tasks = read_operations(native, {}, root, manifest)
                ops.extend(records)
                notices.extend((host, task) for task in tasks)
                paths = file_records(native.members)
                scopes.append(dict(job=job, host=host, opens=len(paths),
                                   health={k:v["status"] for k,v in native.health.items()}))
                by_ordinal = {r["evidence"]["ordinal"]:r for r in records if r["operation"] == "open"}
                for ordinal, raw in paths:
                    observed_paths = {s.decode(errors="replace") for s in (raw.input_path, raw.resolved_path)}
                    if not any(p == route or (p and route.endswith("/" + p)) for p in observed_paths for route in routes):
                        continue
                    op = by_ordinal[ordinal]
                    life = [r for r in records if r["pid"] == op["pid"] and r["birth"] == op["birth"]
                            and r["at"] <= op["at"] and r["operation"] in ("fork", "exec")]
                    parents = {r["creator_pid"] for r in life if r["operation"] == "fork"}
                    hits.append(dict(open=op, argument=raw.input_path.decode(errors="replace"), result=raw.result,
                                     process=life, parent_tasks=[n for n in tasks if n["task_pid"] in parents],
                                     parent_execs=[r for r in records if r["operation"] == "exec" and
                                                   r["pid"] in parents and r.get("cgroup") == raw.cgroup_id and
                                                   r["at"] <= op["at"]]))
        assert jobs == {s["job"] for s in scopes}
        closure = json.loads((slot_dir / "closure.json").read_bytes())
        expected_scopes = {(host, job) for host, details in closure["capture"].items()
                           if host != "white-lion-login" for job in details if job in jobs}
        assert expected_scopes == {(s["host"], s["job"]) for s in scopes}
        for job in sorted(jobs):
            rows.extend(question_units(job, items, ops, notices, calls))
    scores = score(rows, questions=("Q1",))
    original = [row for row in frozen["questions"]["rows"] if row["question"] == "Q1"]
    return dict(trial=slot, capture_tag=packet["capture_tag"], archive_sha256=packet["archive_sha256"],
                worker_scopes=scopes, matching_raw_opens=hits, frozen=original, rescored=scores)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive_dir", type=Path)
    parser.add_argument("slot_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.archive_dir, args.slot_dir), indent=2))
