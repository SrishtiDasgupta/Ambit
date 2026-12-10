"""Check the S3 workload, attribution, source receipts and runtime identity separately."""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "temp/isc-f21/runtime.pyz"))
# Derived review modules live outside the frozen recorder archive.
import src.ambit
src.ambit.__path__.append(str(HERE.parents[2] / "src/ambit"))
from src.ambit.isc_scope_acceptance import archive_closure

HOSTS = [f"white-lion-node{i}" for i in range(1, 5)]
CHANNELS = {"process", "success", "filesystem", "network-connect", "network-dns"}
DATA = ROOT / "temp/isc-scope/contain"


def native_matches_f2(host: str, release: dict) -> bool:
    path = DATA / f"s2-s3-01-f2-result-{host}.json"
    f2 = json.loads(json.loads(path.read_bytes())["stdout"])
    if "release" not in f2:
        f2 = f2["scopes"]["parent"]
    old = f2["release"]["artifacts"].copy()
    new = release["artifacts"].copy()
    del old["runtime.pyz"], new["runtime.pyz"]
    return old == new


def check(slot: str) -> dict:
    wrappers = {}
    evidence = {}
    for host in ["white-lion-login", *HOSTS]:
        path = DATA / f"s2-{slot}-result-{host}.json"
        data = path.read_bytes()
        wrapper = json.loads(data)
        evidence[path.name] = hashlib.sha256(data).hexdigest()
        if wrapper.get("rc") != 0:
            return dict(slot=slot, qualified=False, host=host, error=wrapper.get("stderr"))
        wrappers[host] = json.loads(wrapper["stdout"])
    login = wrappers["white-lion-login"]
    case, = login["controller"]["cases"]
    parent, child = case.get("parent"), case.get("child")
    pin = json.loads((HERE / "candidate.json").read_bytes())["runtime_sha256"]
    issues = []
    statuses = set()
    scope_counts = {}
    for role, expected_chain in [("parent", [parent]), ("child", [parent, child])]:
        scopes = {h: wrappers[h]["scopes"][role] for h in HOSTS if role in wrappers[h]["scopes"]}
        scope_counts[role] = len(scopes)
        issues.extend(archive_closure({h: CHANNELS for h in HOSTS}, scopes))
        for host, s in scopes.items():
            verdict = s["submission_admission"]
            if not (s["release"]["artifacts"]["runtime.pyz"] == pin and verdict["admitted"]
                    and native_matches_f2(host, s["release"]) and verdict["chain"] == expected_chain and not verdict["flagged"]
                    and s["terminal"]["capture_lifecycle_complete"] and s["stack_restored"]
                    and wrappers[host]["restored_idle_hook"]):
                issues.append(dict(host=host, role=role, issue="runtime, admission, capture or restoration"))
            if role == "child":
                statuses.add(verdict["binding"].get("dependency_status"))
                if verdict["source"]["subject"] != parent:
                    issues.append(dict(host=host, issue="child issuer"))
    issues.extend(archive_closure({"white-lion-login": CHANNELS}, {"white-lion-login": login}))
    expected = {"no dependency in submission arguments"} if slot.startswith("s3c-") else {
        "cleared by scheduler; matched submission evidence", "matched submission evidence"}
    science = case["science"]
    if not (statuses and statuses <= expected and login["release"]["artifacts"]["runtime.pyz"] == pin
            and native_matches_f2("white-lion-login", login["release"]) and login["controller_rc"] == 0 and login["terminal"]["capture_lifecycle_complete"]
            and case["parent_state"] == case["child_state"] == "COMPLETED" and science["disposition"] == "passed"):
        issues.append(dict(issue="controller, Slurm, dependency or science"))
    return dict(slot=slot, qualified=not issues, parent=parent, child=child, dependency_status=sorted(statuses),
                science=science, worker_scopes=scope_counts, issues=issues, inputs_sha256=evidence)


if __name__ == "__main__":
    row = check(sys.argv[1])
    path = HERE / (sys.argv[1] + ".json")
    path.write_text(json.dumps(row, indent=2) + "\n")
    print(row["slot"], row["qualified"], row.get("issues"))
    sys.exit(0 if row["qualified"] else 1)
