"""Verify the frozen E1 controls and the three-job qualification including unbound execution."""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parents[2] / "temp/isc-f21"
sys.path.insert(0, str(WORK / "runtime.pyz"))
# Derived review modules live outside the frozen recorder archive.
import src.ambit
src.ambit.__path__.append(str(HERE.parents[2] / "src/ambit"))
from src.ambit.isc_scope_acceptance import archive_closure
from src.ambit.isc_scope_e1_review import CHANNELS, review

from check_slot import native_matches_f2

PIN = json.loads((HERE / "candidate.json").read_bytes())["runtime_sha256"]


def e1():
    result = review(WORK / "e1")
    captures = result.pop("captures", {})
    result["runtime_verified"] = len(captures) == 2 and all(
        c["release"]["artifacts"]["runtime.pyz"] == PIN and native_matches_f2(h, c["release"]) for h, c in captures.items())
    result["idle_hook_restored"] = captures.get("white-lion-node4", {}).get("restored_idle_hook")
    result["qualified"] = bool(result["qualified"] and result["runtime_verified"] and result["idle_hook_restored"])
    return result


def chain():
    captures, pins = {}, {}
    for path in (WORK / "chain/qualification").glob("isc-transit-f21-white-lion-*.json"):
        wrapper = json.loads(path.read_bytes())
        assert wrapper["rc"] == 0, (path, wrapper.get("stderr"))
        captures[path.stem.removeprefix("isc-transit-f21-")] = json.loads(wrapper["stdout"])
        pins[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    login = captures["white-lion-login"]
    jobs, prior = [], []
    participants = {"white-lion-login": login}
    issues = []
    for i, role in enumerate(("first", "second", "third"), start=1):
        host = f"white-lion-node{i}"
        capture = captures[host]
        participants[host] = capture
        record = login["controller"][role]
        job = record["job"]
        decision = capture["decision"]
        if not (capture["role"] == role and decision["admitted"] and not decision["flagged"]
                and record["terminal"] == f"{job}|COMPLETED|0:0" and decision["chain"] == [*prior, job]
                and capture["job"] == job and capture["stack_restored"] and capture["restored_idle_hook"]):
            issues.append(role)
        if prior and not (decision["source"]["subject"] == prior[-1] == record["previous"]
                          and record["rank"] == 0 and record["container"] == (i == 2)
                          and "matched submission evidence" in decision["binding"]["dependency_status"]):
            issues.append(role + "-continuation")
        jobs.append(dict(role=role, terminal=record["terminal"], decision=decision))
        prior.append(job)
    outside = captures["white-lion-node4"]
    outsider = login["outside_job"]
    if not (outside["job"] == outsider and outside["decision"]["flagged"] and not outside["decision"]["admitted"]
            and login["outside_terminal"] == f"{outsider}|COMPLETED|0:0" and outside["restored_idle_hook"]):
        issues.append("unbound execution")
    if login["controller_rc"] != 0 or any(c["release"]["artifacts"]["runtime.pyz"] != PIN
            or not native_matches_f2(h, c["release"]) or not c["terminal"]["capture_lifecycle_complete"] for h, c in participants.items()):
        issues.append("controller, runtime or capture")
    issues.extend(archive_closure({h: CHANNELS for h in participants}, participants))
    return dict(qualified=not issues, issues=issues, jobs=jobs, inputs_sha256=pins,
                outside_terminal=login["outside_terminal"], outside_decision=outside["decision"])


if __name__ == "__main__":
    kind = sys.argv[1]
    result = {"e1": e1, "chain": chain}[kind]()
    (HERE / (kind + "-qualification.json")).write_text(json.dumps(result, indent=2) + "\n")
    print(kind, result["qualified"])
    sys.exit(0 if result["qualified"] else 1)
