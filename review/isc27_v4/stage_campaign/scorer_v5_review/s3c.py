"""Offline adapter for retained S3c fixtures. Run from repository root with PYTHONPATH=."""
import csv
import hashlib
import json
import re
import shlex
import tarfile
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from review_io import ACCT, collect
from src.ambit.isc_campaign_v4_normalize import link_submissions, make_units, read_operations
from src.ambit.isc_campaign_v4_analysis import VIEWS, score
from src.ambit.isc_e1a_binding import parse_snapshot
from src.ambit.isc_scope_replay_source import read_transport

OUT = Path(__file__).parent
VALIDATION = Path("review/isc27_v4/stage_f21/validation")
DATA = Path("temp/isc-scope/contain")
FREEZE = Path("review/isc27_v4/stage_campaign/scorer_v3/freeze.json")
QUESTIONS = ("Q1", "Q2", "Q3", "Q4", "Q7")
EXTRA = ("V4+dependency", "host/time", "host/time half-open")
SLOTS = [f"s3c-{suffix}" for suffix in
         ("03-f21", "04-f21", "05-f21", "01-f21r2", "02-f21r2", *(f"{i:02}-coloc" for i in range(1, 6)))]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def on_host(expr, host):
    if "[" not in expr:
        return expr == host
    prefix, lower, upper = re.fullmatch(r"(.+)\[(\d+)-(\d+)\]", expr).groups()
    return host in {f"{prefix}{i}" for i in range(int(lower), int(upper) + 1)}


def role_call(role):
    return {"parent": "parent-call", "overlap": "overlap-call"}[role]


def direct_roles(roles):
    return [role for role in roles if role != "child"]


def bind_direct_call(ops, call, name, span):
    matches = [op for op in ops if op["operation"] == "exec" and op["job"] is None
               and op["host"] == call["host"] and op["boot"] == call["boot"]
               and op.get("argv") == span["argv"] and op.get("birth") is not None
               and call["dispatch_ns"] <= op["birth"] <= op["at"] <= call["returned_ns"]]
    if len(matches) == 1:
        matches[0]["executor_calls"] = sorted(set(matches[0]["executor_calls"]) | {name})


def replay(slot, root, accounts, population):
    case_dir = DATA / "s2-ordinary" / slot
    trial, = read(case_dir / "controller-result.json")["cases"]
    case = case_dir / trial["case"]
    parent, child = trial["parent"], trial["child"]
    roles = ["parent", "child"] + (["overlap"] if "overlap" in trial else [])
    files = {}
    def load(path):
        files[str(path)] = sha(path)
        return read(path)
    def stage(name, data):
        target = root / name
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text(json.dumps(data))
        manifest["files"][name] = {}
    manifest = {"files": {}, "shared_filesystem_roots": ["/nfshome"]}
    stage("fixture.json", {"workflow": "lammps"})
    context_path = case / "injob-context.json"
    context = load(context_path)
    assert (context["parent"], context["child"], context["submit_step"]) == (parent, child, "batch")
    fixed = load(case / "result.json")
    assert fixed == trial and trial["science"]["disposition"] == "passed"
    snapshots, jobs, calls, direct, scripts = {}, [], {}, {}, {}
    for role in roles:
        job = trial[role]
        sched = case / f"{role}-scheduler.json"
        snapshots[job] = [(parse_snapshot(load(sched)["stdout"]), {"file": str(sched)})]
        accounting = case / f"accounting-{job}.json"
        assert f"{job}|COMPLETED|0:0|" in load(accounting)["stdout"]
        jobs.append(dict(job=job, recipe={"child":"restart","parent":"seed","overlap":None}[role],
                         failed=False, state="COMPLETED", hosts=trial["nodes"], evidence=[{"file":str(accounting)}]))
        script = case / f"{role}.sbatch"
        files[str(script)] = sha(script)
        if role != "overlap":
            line, = [line for line in script.read_text().splitlines() if "/usr/bin/apptainer exec " in line
                     and re.search(r"/lmp -in /inputs/", line)]
            binds = re.findall(r"--bind (\S+)", line)
            scripts[role] = (line, binds)
            stage(f"jobs/{job}/launch.json", {"binds":binds})
        if role != "child":
            receipt = case / ("returned-tool-result.json" if role == "parent" else "overlap-tool-result.json")
            stdout = load(receipt)["stdout"]
            assert stdout.strip() == job
            direct[job] = role_call(role)
            span = load(case / f"{role}-submit.json")
            calls[role_call(role)] = dict(stdout=stdout, transcript={"file":str(receipt)}, pid=None,
                host=span["before"]["host"], boot=span["before"]["boot_id"],
                dispatch_ns=span["before"]["boot_low"], returned_ns=span["after"]["boot_high"])

    ops, notices, native = [], [], defaultdict(list)
    proofs, handoff = [], []
    qualification = load((VALIDATION if "coloc" in slot else VALIDATION.parent) / f"{slot}.json")
    qualification = qualification.get("validation", qualification)
    assert qualification["qualified"]
    for host in ["white-lion-login", *trial["nodes"]]:
        wrapper = DATA / f"s2-{slot}-result-{host}.json"
        assert sha(wrapper) == qualification["inputs_sha256"][wrapper.name]
        payload = json.loads(load(wrapper)["stdout"])
        path = DATA / f"s2-{slot}-replay-{host}.tar.gz"
        files[str(path)] = sha(path)
        login = host.endswith("login")
        if not login:
            admission = payload["scopes"]["child"]["submission_admission"]
            proofs.append(admission)
        with tarfile.open(path) as archive:
            dirs = [name.split("/")[0] for name in archive.getnames() if name.endswith("/replay/capture-binding.json")]
        for role in ([None] if login else ["parent","child"]):
            directory = "" if login else next(d for d in dirs if d.endswith("-"+role))
            job = trial[role] if role else None
            capture = read_transport(path, expected_host=host, expected_job=job,
                                     expected_transport_sha256=files[str(path)], directory=directory)
            obs, witnesses, ranks = read_operations(capture, calls, root, manifest)
            for row in obs:
                row["initial_step"] = False  # No campaign initial-step receipt supplied by the historical fixture.
                if (parent == "16496" and row.get("object_id") and row["object_id"][-1] == 6699942
                    and row.get("application") and row.get("rank")==0 and row["success"]):
                    handoff.append({k:row[k] for k in ("job","step","rank","host","pid","flags","path","object_id","evidence")})
            ops.extend(obs)
            notices.extend((host,n) for n in ranks)
            for identifier, witness in witnesses:
                native[identifier].append((job,witness))
    # Fixed harness receipts bracket one direct subprocess rather than a shell.
    # Join that subprocess to an observed birth and exec using its full argv,
    # host, boot and measured interval. Refuse concurrent identical candidates.
    for role in direct_roles(roles):
        span = load(case / f"{role}-submit.json")
        bind_direct_call(ops, calls[role_call(role)], role_call(role), span)
    for job in jobs:
        job.update(ACCT[job["job"]])
    links, _, bindings, creators = link_submissions(jobs,snapshots,native,ops,[])
    scope, launch = creators[child]
    assert scope == parent and launch["filename"] == "/usr/bin/sbatch" and launch["step"] != "0"
    assert all(p["admitted"] and p["binding"]["verdict"]=="unique" and p["chain"]==[parent,child]
               and p["binding"]["native_pid"]==launch["pid"] for p in proofs)
    ctx, event, output = next(w for job,w in native[child] if job==scope)
    stdout = output.prefix[:output.bytes_written].decode()
    assert stdout.strip()==child and event.tgid==launch["pid"]
    historical = direct[scope] if parent in creators and creators[parent][0] is None else None
    assert historical == "parent-call"
    units = make_units(root,manifest,calls,jobs,ops,notices,links,creators)
    all_units = list(units)
    inventories = [u for u in units if u["question"]=="Q3"]
    attributed = {}
    for view in VIEWS:
        owners = [(u["unit"][0],u["views"][view]) for u in inventories if view in u["views"]
                  and any(a["job"]==child for a in u["views"][view]["value"]["allocations"])]
        if len(owners)==1:
            owner, answer = owners[0]
            attributed[view] = dict(label="resolved",value=owner,evidence=answer["evidence"])
    # The estimand is the continuation's creating call, not partial work in the parent call or a companion input.
    units = [u for u in units if u["question"] in QUESTIONS and u["question"]!="Q3"
             and u["unit"][0]!=trial.get("overlap")]
    fixed_truth = {"source":"fixed_fixture","value":"parent-call","evidence":[{"file":str(context_path)},
        {"file":str(case/"parent.sbatch")},{"file":str(case/"child-submit.json")}]}
    q3 = dict(question="Q3",unit=[child,"creating-call"],eligible=True,views=attributed,truth=fixed_truth)
    units.append(q3)
    for question in ("Q2","Q7"):
        assert not any(u["question"]==question for u in units)
        units.append(dict(question=question, unit=["no eligible unit"], eligible=False,views={}))
    # Independent job scripts and application logs give the fixture's backing paths.
    for u in units:
        if u["question"]!="Q1":
            continue
        job, _, _, item = u["unit"]
        role = "parent" if job==parent else "child"
        script, binds = scripts[role]
        inside = re.search(r"/lmp -in (\S+)",script)[1] if item=="input-script" else "/seed/final.restart"
        log = case / role / "log.lammps"
        files[str(log)] = sha(log)
        if item=="checkpoint":
            assert "read_restart /seed/final.restart" in log.read_text()
        matches = [(len(dest),src+inside[len(dest):]) for b in binds for src,dest,_ in [b.split(":")]
                   if inside==dest or inside.startswith(dest+"/")]
        path = max(matches)[1]
        u["truth"] = dict(source="fixed_fixture",value=dict(origin="staged" if item=="checkpoint" else "job-script",path=path),
                          evidence=[{"file":str(case/f"{role}.sbatch")},{"file":str(log)}])
    collect(slot,all_units,jobs,ops)
    submitted = accounts[child]
    host = snapshots[child][0][0]["host"]
    candidates = [r for r in population if r["JobIDRaw"]!=child and on_host(r["NodeList"],host)
                  and r["Start"]<=submitted["Submit"]<=r["End"]]
    def prediction(rows):
        return direct.get(rows[0]["JobIDRaw"]) if len(rows)==1 else None
    strict = [r for r in candidates if r["End"]!=submitted["Submit"]]
    deps = [arg.removeprefix("--dependency=afterok:") for arg in shlex.split(submitted["SubmitLine"])
            if arg.startswith("--dependency=afterok:")]
    assert not deps
    sources = [{"file":str(case/"child-scheduler.json")},{"file":str(VALIDATION/"host_time_population.psv")},
               *[calls[call]["transcript"] for call in direct.values()]]
    predictions = [None,prediction(candidates),prediction(strict)]
    rows = score(units,questions=QUESTIONS)["rows"]
    for variant, pred in zip(EXTRA,predictions):
        # The frozen scorer has five view slots. Each extension is a separate V4 input.
        q3["views"]["V4"] = dict(label="resolved",value=pred,evidence=sources) if pred else {}
        for row in score(units,questions=QUESTIONS)["rows"]:
            if row["view"]=="V4":
                rows.append(dict(row,view=variant))
    q3["views"]={"AMBIT":dict(label="resolved", value=historical,evidence=[launch["evidence"],
                 {"file":str(VALIDATION/"facts"/f"{slot}.json")}])}
    historical_row = next(r for r in score([q3])["rows"] if r["view"]=="AMBIT")
    if parent=="16496":
        assert launch["pid"]==295519 and stdout=="16497\n"
        assert {(r["job"],r["step"],r["flags"],r["evidence"]["ordinal"]) for r in handoff}=={
            (parent,"0",0x241,3566),(child,"0",0,3843)}
    return dict(slot=slot,parent=parent,child=child,other=trial.get("overlap"),rows=rows,
                historical_q3=historical_row,inputs=files,bindings=bindings,
                frozen_call_inventories=inventories, candidates=candidates,half_open=strict,submit_line=submitted["SubmitLine"],
                exec=launch["evidence"],pid=launch["pid"],stdout=stdout,submit_step=context["submit_step"],
                handoff=handoff)


if __name__=="__main__":
    population_path = VALIDATION/"host_time_population.psv"
    accounting_path = Path("temp/f21-validation/accounting.psv")
    with population_path.open() as stream:
        population = list(csv.DictReader(stream,delimiter="|"))
    with accounting_path.open() as stream:
        accounts = {r["JobIDRaw"]:r for r in csv.DictReader(stream,delimiter="|")}
    runs = []
    for slot in SLOTS:
        with TemporaryDirectory() as tmp:
            runs.append(replay(slot,Path(tmp),accounts,population))
        print(slot,flush=True)
    (OUT/"s3c.json").write_text(json.dumps(dict(baseline_commit="484e0ff8",
        accounting_sha256=sha(accounting_path),population_sha256=sha(population_path),runs=runs),indent=1)+"\n")
