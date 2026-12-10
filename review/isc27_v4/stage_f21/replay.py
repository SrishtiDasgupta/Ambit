"""Reevaluate every accepted F2 scenario admission from its pinned native stream."""
import hashlib
import json
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE = HERE.parent / "stage_f2"
RUNTIME = ROOT / "temp/isc-f21/runtime.pyz"
sys.path.insert(0, str(RUNTIME))
from src.ambit.isc_e1_native import binding_for, submission_witnesses
from src.ambit.isc_transitive_scope import decide
from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout


def load(p):
    return json.loads(p.read_bytes())


def source(path, digest, directory=""):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    with tarfile.open(path) as a:
        prefix = (directory + "/" if directory else "") + "replay/"
        scope = json.load(a.extractfile(prefix + "capture-profile.json"))["observed_cgroup"]
        ev = decode_successful_exec_with_stdout(a.extractfile(prefix + "success/events.jsonl").read())
        return scope, list(submission_witnesses(ev))


def main():
    assert hashlib.sha256(RUNTIME.read_bytes()).hexdigest() == load(HERE / "candidate.json")["runtime_sha256"]
    reference = {r["slot"]: r["decisions"] for r in load(BASE / "admission_replay.json")["rows"]}
    results = []
    for r in load(BASE / "attempts.json")["rows"]:
        if r["cohort_status"] not in ("accepted", "replay-equivalent"):
            continue
        slot = r["slot"]
        paths = r["archives_sha256"]
        login_name, = [name for name in paths if name.endswith("-white-lion-login.tar.gz")]
        prefix = login_name.split("-replay-white-lion-login.tar.gz")[0]
        sources = [source(ROOT / login_name, paths[login_name])]
        workers = {}
        for i in range(1, 5):
            host = f"white-lion-node{i}"
            workers[host] = json.loads(load(ROOT / f"{prefix}-result-{host}.json")["stdout"])
            if slot.startswith("s3-"):
                name = f"{prefix}-replay-{host}.tar.gz"
                sources.append(source(ROOT / name, paths[name], workers[host]["scopes"]["parent"]["replay_location"]))
        for host, worker in workers.items():
            admitted = {}
            for role in sorted(r["jobs"], key=lambda key: key == "child"):
                job = r["jobs"][role]
                obs = worker["scopes"][role] if "scopes" in worker else worker
                expected = obs.get("submission_admission") or reference[slot][job]
                observations = []
                for scope, witnesses in sources:
                    candidates = [p for j, p in witnesses if j == job]
                    proof = expected["binding"].get("submission_evidence") if candidates else None
                    answer = binding_for(obs["live_scheduler"], candidates, allow_wait=True, dependency_evidence=proof)
                    observations.append((scope, answer))
                actual = decide(job, observations, admitted)
                results.append(dict(slot=slot, host=host, job=job, equal=actual == expected))
                admitted[job] = actual
    assert len({r["slot"] for r in results}) == 25
    (HERE / "admission_replay.json").write_text(json.dumps(results, indent=2) + "\n")
    print("equal", sum(r["equal"] for r in results), "of", len(results))
    assert all(r["equal"] for r in results)


if __name__ == "__main__":
    main()
