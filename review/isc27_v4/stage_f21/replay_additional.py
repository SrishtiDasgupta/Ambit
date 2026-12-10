"""Replay available admitted worker receipts from the later F2 S3 experiments."""
from replay import HERE, ROOT, binding_for, decide, load, source
import hashlib
import json

root = ROOT / "temp/isc-scope/contain"
rows = []
pins = {}
for family in ("s3b", "s3c", "s3d"):
    for n in range(1, 6):
        slot = f"{family}-{n:02}"
        workers = {}
        sources = []
        prefix = "s2-" + slot
        for path in sorted(root.glob(prefix + "-result-*.json")):
            host = path.stem.split("-result-")[1]
            record = load(path)
            archive = root / f"{prefix}-replay-{host}.tar.gz"
            if archive.exists():
                sha = hashlib.sha256(archive.read_bytes()).hexdigest()
                pins[archive.name] = sha
            if host.endswith("login"):
                if archive.exists():
                    sources.append(source(archive, sha))
                continue
            if not record.get("stdout", "").startswith("{"):
                continue
            scopes = json.loads(record["stdout"]).get("scopes", {})
            if "parent" in scopes and archive.exists():
                sources.append(source(archive, sha, scopes["parent"]["replay_location"]))
            workers[host] = scopes
        for path in sorted((ROOT / "temp/isc-f21/retained").glob(slot + "-white-lion-node*.json")):
            host = path.stem[len(slot) + 1:]
            captured = load(path)
            previous = workers.setdefault(host, {}).setdefault("parent", captured)
            assert previous == captured
            pins[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        for host, scopes in workers.items():
            previous = {}
            for role in ("parent", "child"):
                obs = scopes.get(role, {})
                expected = obs.get("submission_admission", {})
                if not expected.get("admitted"):
                    continue
                job = obs["job"]
                observations = []
                for scope, witnesses in sources:
                    candidates = [p for j, p in witnesses if j == job]
                    evidence = expected["binding"].get("submission_evidence") if candidates else None
                    observations.append((scope, binding_for(obs["live_scheduler"], candidates,
                                         allow_wait=True, dependency_evidence=evidence)))
                actual = decide(job, observations, previous)
                rows.append(dict(slot=slot, host=host, job=job, equal=actual == expected))
                previous[job] = actual
(HERE / "additional_replay.json").write_text(json.dumps(dict(rows=rows, archives=pins), indent=2) + "\n")
print(sum(r["equal"] for r in rows), "of", len(rows))
assert rows and all(r["equal"] for r in rows)
