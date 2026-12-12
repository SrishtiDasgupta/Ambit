"""Re-run the retained enrolled controls without contacting the cluster."""
from contextlib import redirect_stdout
import gzip
import hashlib
from io import StringIO
import json
from pathlib import Path
import runpy
import sys
import tarfile

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / 'launcher_binding'
ROOT = next(parent for parent in HERE.parents if (parent/'src/ambit').is_dir())
sys.path.insert(0, str(ROOT))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replay(tag, previous):
    journal_tag = tag if tag == 'f23uid04' else tag+'retry'
    original = json.loads((OLD/previous).read_bytes())
    live_copy = ROOT/'temp/launcher-receipt-build'
    inputs = [OLD/previous, OLD/(journal_tag+'-operator.jsonl'), OLD/(journal_tag+'-clients.jsonl')]
    for frozen in sorted((OLD/'catalog-evidence').glob(tag+'-*.json.gz')):
        copied = live_copy/frozen.name.removesuffix('.gz')
        assert json.loads(copied.read_bytes()) == json.loads(gzip.decompress(frozen.read_bytes()))
        inputs.append(frozen)
    inputs.extend(sorted((ROOT/'temp'/('isc-campaign-shell-'+tag)).glob('*-evidence.tar.gz')))
    output=StringIO()
    argv=sys.argv
    try:
        sys.argv=[str(OLD/'qualify.py'),tag]
        with redirect_stdout(output):
            state = runpy.run_path(str(OLD/'qualify.py'),run_name='__main__')
    finally:
        sys.argv=argv
    result=json.loads(output.getvalue())
    from src.ambit.isc_launcher_binding import resolve_launchers
    rows = state["rows"]
    e1 = {}
    for job, decision in result["e1"].items():
        if decision["verdict"] != "unique" or decision["guard"] != ["pass"]:
            continue
        scope, (_, event, _) = state["proofs"][job][0]
        matches = [r for r in rows if (r["job"], r["pid"], r["start"]) == (scope, event.tgid, event.boot_ns)]
        if len(matches) == 1:
            e1[matches[0]["id"]] = str(job)
    def adjudicate(receipts, calls, generations=rows, environments=None):
        return resolve_launchers(generations, receipts, state["inventories"], calls, state["session_audits"],
                                 uid=39200065, all_images=state["all_images"], prospective=True,
                                 verified_e1=e1, job_environments=environments)
    alloc, steps, edges, guards = adjudicate(state["clients"], state["calls"])
    result.update(allocation_calls=alloc, step_calls={".".join(key):v for key,v in steps.items()},
                  edges=edges, guards=guards)
    expected = {"f23uid04":{"16826":["direct"]}, "f23uid05":{},
                "f23uid06":{}}
    assert alloc == expected[tag]
    assert result["step_calls"] == original["step_calls"]
    assert result["e1_calls"] == original["e1_calls"]
    negatives = []
    sensitivity = {}
    if tag == "f23uid06":
        # Explicit counterfactual for the two otherwise authenticated receipts.
        passed = {j: {"status": "pass"} for j in ("16833", "16834")}
        conditional, _, _, _ = adjudicate(state["clients"], state["calls"], environments=passed)
        assert conditional == {j:["same-session"] for j in passed}
        sensitivity = dict(assumed_job_environments=passed, allocation_calls=conditional)
    if tag == "f23uid06":
        # Withhold only the competitor's receipt and call ancestry. The target's sender,
        # call and Slurm snapshot stay intact. The native competitor remains in the session.
        clients = [r for r in state["clients"] if str(r.get("job")) != "16834"]
        competitor = next(r["exec"] for r in edges if r["edge"]=="step" and r["job"]=="16834")
        reduced = [dict(r, ancestry=[]) if r["id"]==competitor else r for r in rows]
        _, surviving_steps, check, _ = adjudicate(clients, state["calls"], reduced, passed)
        row = next(r for r in check if r["edge"]=="allocation" and r["job"]=="16833")
        assert surviving_steps["16833","0"] == ["same-session"]
        assert row["status"]=="ambiguous" and len(row["possible"])==2 and not row["calls"]
        negatives.append(dict(removed_receipt="16834", removed_ancestry=competitor,
                              surviving_target_step=surviving_steps["16833","0"], decision=row))
    from src.ambit.isc_launcher_guard import apply_job_environment
    trial = ROOT/"temp"/("isc-campaign-shell-"+tag)
    def sidecar(name):
        return "operator/job-environment/" in str(name) and str(name).endswith(".env-vars")
    present = [str(p) for p in trial.rglob("*.env-vars") if sidecar(p)]
    for path in inputs:
        if path.name.endswith("-evidence.tar.gz"):
            with tarfile.open(path) as archive:
                present.extend(n for n in archive.getnames() if sidecar(n))
    if present:
        raise ValueError(f"Sealed job environments must be evaluated: {present}")
    env = {job:apply_job_environment(job, {}, "pass") for job in set(result["e1_calls"]) |
           {r["job"] for r in edges} | {r["job"] for r in result["missing_step_receipts"]}}
    final = {kind:{key:calls for key,calls in result[kind].items() if env[key.split(".")[0]]=="pass"}
             for kind in ("allocation_calls","step_calls","e1_calls")}
    return dict(control=tag, withheld_evidence_controls=negatives, counterfactual=sensitivity,
                final_prospective=dict(final, job_environments=env),
                verified_e1=e1, inputs={str(p.relative_to(ROOT)):sha(p) for p in inputs},
                previous={k:original[k] for k in ('allocation_calls','step_calls','e1_calls')},
                **{k:result[k] for k in ('allocation_calls','step_calls','edges','e1','e1_calls',
                                         'guards','missing_step_receipts','swapped_ids','rejected')})


if __name__=='__main__':
    data=[replay(tag,previous) for tag,previous in [('f23uid04','qualification.json'),
          ('f23uid05','external-control.json'),('f23uid06','extended-control.json')]]
    print(json.dumps(data,indent=2,sort_keys=True))
