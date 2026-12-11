"""Replay F2.4 qualification archives through the campaign's submission reader."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import tarfile

from src.ambit.isc_campaign_shell_index import call_view, read_groups
from src.ambit.isc_campaign_v4_normalize import link_submissions, parse_snapshot, read_operations
from src.ambit.isc_scope_replay_source import read_transport

OUT = Path(__file__).parent
STAGES = OUT.parents[1]
CASES = (
    (STAGES/"stage_f24/qualification/round", "16711", "16712"),
    (OUT.parent/"analysis_f25/admission/initial-control", "16741", "16742"),
    (OUT.parent/"analysis_f25/admission/final-control", "16745", "16746"),
)


def qualify(root, parent, child):
    receipt = root/"shell-receipts.json"
    groups = json.loads(receipt.read_bytes())
    indexed, issues = read_groups(receipt)
    calls = {k: call_view(groups, v, k) for k,v in indexed.items() if v["status"] != "unresolved"}
    ops, jobs, gaps = [], [], []
    snapshots, proofs = defaultdict(list), defaultdict(list)
    pins = {receipt.name: hashlib.sha256(receipt.read_bytes()).hexdigest()}
    for path in sorted(root.glob("*-evidence.tar.gz")):
        host = path.name.removesuffix("-evidence.tar.gz")
        pins[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        with tarfile.open(path) as archive:
            for member in archive:
                if member.name in {f"scheduler/{j}.json" for j in (parent,child)}:
                    data = json.load(archive.extractfile(member))
                    assert data["rc"] == 0
                    job = Path(member.name).stem
                    line, = [line.split("|") for line in data["stdout"].splitlines() if line.split("|")[0] == job]
                    jobs.append(dict(job=job, start=line[-2], end=line[-1]))
                if member.name in {f"job-{j}/scontrol.txt" for j in (parent,child)}:
                    snap = parse_snapshot(archive.extractfile(member).read().decode())
                    snapshots[snap["job"]].append((snap,dict(file=str(path),member=member.name)))
                if not (member.name == "replay/success/events.jsonl" or member.name.endswith("/replay/success/events.jsonl")):
                    continue
                scope = None if member.name.startswith("replay/") else member.name.split("/")[0].removeprefix("job-")
                replay = read_transport(path,expected_host=host,expected_job=scope,
                    expected_transport_sha256=pins[path.name],directory=f"job-{scope}" if scope else "")
                rows,witnesses,_ = read_operations(replay,calls,root,{"files":{}})
                ops.extend(rows)
                if replay.health["success"]["status"] != "clean":
                    gaps.append(f"{host}/{scope}")
                for job, witness in witnesses:
                    proofs[job].append((scope,witness))
    assert {j["job"] for j in jobs} == {parent, child}
    links,_,bindings,creators = link_submissions(jobs,snapshots,proofs,ops,gaps)
    evidence = next(b for b in bindings if b["job"] == child)
    chain = []
    if child in creators:
        scope, submitter = creators[child]
        assert scope == parent
        for ref in (submitter.get("batch_origin") or {}).get("evidence",[]):
            row, = [r for r in ops if r["evidence"] == ref]
            keys = ("operation","pid","uid","creator_pid","creator_uid","creator_comm","filename","cgroup","evidence")
            chain.append({k: row[k] for k in keys if k in row})
        evidence["submitter_leaf"] = submitter.get("cgroup")
        evidence["submitter_uid"] = submitter.get("uid")
    return dict(parent=parent,child=child,links=links,bindings=bindings,chain=chain,
                archives=pins,receipt_issues=issues,capture_gaps=gaps)


if __name__ == "__main__":
    results = [qualify(*args) for args in CASES]
    (OUT/"qualification.json").write_text(json.dumps(results,indent=2)+"\n")
    for result in results:
        print(result["child"],result["links"],result["capture_gaps"])
