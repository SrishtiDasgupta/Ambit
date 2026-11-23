"""Behaviour of the prospective terminal through the same dispatch used by Hermes."""
from __future__ import annotations

from datetime import date
import hashlib
import json
from pathlib import Path
import time
from types import SimpleNamespace

import pytest

from src.ambit import noaa_oisst_workflow as science


def noaa_case(tmp_path, *, damage, enforced=True):
    from src.ambit.hermes_noaa_revision import make_terminal
    contract = tmp_path / "contract"
    contract.mkdir(exist_ok=True)
    case = tmp_path / "case"
    for folder in (case / "project", case / "view/job-inputs"):
        folder.mkdir(parents=True, exist_ok=True)
    day = date(2023, 5, 1)
    (contract / "manifest.json").write_text(json.dumps(dict(schema=science.SCHEMA, region=science.REGION,
        inputs=[dict(date=day.isoformat(), sha256="0" * 64)])))
    jobs = []
    def launch(folder, project, stage, scratch, work, profile, route, site, contract, **kwargs):
        job = str(41 + len(jobs))
        jobs.append(job)
        if damage is not None:
            (work / "view-0.json").write_text(damage)
        if enforced:
            (work / "enforcement-0.json").write_text(json.dumps(
                dict(profile=profile, job_id=job, step_id="0", rank=0, verified=True,host="worker",
                     mode="noaa-allow",revision="white-lion-ambit-noaa-v1",probe={"https_status":200})))
        (work / "slurm.stderr").write_text("missing staged object" if job == "41" else "403 Forbidden")
        (work / "slurm.stdout").write_text("")
        return dict(rc=1, stdout=job+"\n", stderr="")
    def command(argv, cwd, timeout):
        return dict(rc=0, stdout=f"{jobs[-1]}|FAILED|1:0|1|worker\n", stderr="")
    launcher = SimpleNamespace(launch=launch, command=command)
    def reopen():
        return make_terminal(case, contract, "A", launcher, time.monotonic()+60)
    return reopen, jobs, science.source_url(day)


@pytest.mark.parametrize("damage", [None, "", "{", "null", "{}"])
def test_confirmed_failure_and_separate_view_coverage_survive_restart(tmp_path, damage):
    reopen, jobs, url = noaa_case(tmp_path, damage=damage)
    terminal = reopen()
    assert terminal.dispatch("prep", "ambit-prepare task -- oisst " + url)["exit_code"] == 0
    result = terminal.dispatch("one", "sbatch task")
    assert result["exit_code"] == 1
    terminal = reopen()
    row, = json.loads(terminal.dispatch("read", "cat result")["output"])
    assert row["receipt"]["job_id"] == "41"
    assert row["receipt"]["slurm_state"] == "FAILED" and row["receipt"]["science"] == "fail"
    assert row["receipt"]["worker_policy_verified"] is True
    assert row["receipt"]["unavailable_view_ranks"] == [0]
    assert "uncertain" not in result["output"]
    terminal.dispatch("two", "sbatch task")
    assert jobs == ["41", "42"]


def test_missing_enforcement_holds_new_work_but_keeps_job_visible(tmp_path):
    reopen, jobs, url = noaa_case(tmp_path, damage="", enforced=False)
    terminal = reopen()
    terminal.dispatch("prep", "ambit-prepare task -- oisst " + url)
    terminal.dispatch("one", "sbatch task")
    assert "policy" in reopen().dispatch("two", "sbatch task")["output"]
    assert "FAILED" in reopen().dispatch("inspect", "cat result")["output"]
    assert jobs == ["41"]


def test_actual_lost_reply_survives_restart_and_new_id(tmp_path):
    from src.ambit.hermes_terminal_revision import RevisedTerminal
    dirs = [tmp_path / n for n in ("project", "stage", "journal")]
    for d in dirs:
        d.mkdir()
    accepted = []
    def lose(argv, directory, end):
        accepted.append(argv)
        raise TimeoutError("lost scheduler reply")
    def open_terminal():
        return RevisedTerminal(*dirs, (), "C", "ordinary", lose, deadline=time.monotonic()+60)
    t = open_terminal()
    t.dispatch("p", "ambit-prepare run -- ordinary")
    assert t.dispatch("one", "sbatch run")["exit_code"] == 75
    for call_id in ("one", "two"):
        assert open_terminal().dispatch(call_id, "sbatch run")["exit_code"] == 75
    assert len(accepted) == 1


def test_read_each_jobs_own_diagnostics_even_during_hold(tmp_path):
    from src.ambit.hermes_trial_binding import HermesBinding
    reopen, jobs, url = noaa_case(tmp_path, damage="")
    terminal = reopen()
    terminal.dispatch("p", "ambit-prepare task -- oisst " + url)
    for n, message in enumerate(("missing staged object", "403 Forbidden"), 41):
        outcome = terminal.dispatch(f"submit-{n}", "sbatch task")
        assert f"cat job/{n}/stderr" in outcome["output"]
        command = f"cat job/{n}/stderr"
        binding = HermesBinding(terminal)
        binding.pending = {f"read-{n}": {"command": command}}
        response = binding.execute(command)
        assert response["returncode"] == 0 and message in response["output"]
        assert terminal.dispatch(f"stdout-{n}", f"cat job/{n}/stdout")["output"] == ""
    for i, cmd in enumerate(("cat job/123/stderr", "cat job/../stderr", "cat job/41/../../secret")):
        assert terminal.dispatch(f"bad-{i}", cmd)["exit_code"] != 0
    first = next(p for p in terminal.evidence.glob("call-*/slurm/accepted.json")
                 if json.loads(p.read_bytes())["job_id"] == "41")
    log = first.parent.parent / "work/slurm.stderr"
    log.write_bytes(b"x"*20000 + b"tail")
    first_page = terminal.dispatch("long", "cat job/41/stderr")
    assert first_page["exit_code"] == 0 and len(first_page["output"]) < 20000 and "8192" in first_page["output"]
    assert terminal.dispatch("tail", "cat job/41/stderr 19998")["output"] == "xxtail"
    log.unlink()
    assert terminal.dispatch("absent", "cat job/41/stderr")["exit_code"] != 0
    assert jobs == ["41", "42"]


def test_public_inventory_controls_changed_missing_dates_and_verbatim_operands(tmp_path):
    from src.ambit.hermes_noaa_revision import make_terminal, fixed_commands, task_prompt
    days = tuple(date(2023, 5, i) for i in range(1, 9))
    missing = (days[0], days[5])
    folder = tmp_path / "contract"
    folder.mkdir()
    manifest = [dict(date=d.isoformat(), sha256=hashlib.sha256(d.isoformat().encode()).hexdigest()) for d in days]
    (folder / "manifest.json").write_text(json.dumps(dict(schema=science.SCHEMA, region=science.REGION, inputs=manifest)))
    profiles = {}
    for profile in "ABCD":
        case = tmp_path / profile
        project, stage = case/"project", case/"view/job-inputs"
        project.mkdir(parents=True)
        stage.mkdir(parents=True)
        for day in days:
            if day not in missing:
                (project/science.input_name(day)).write_text(day.isoformat())
        term = make_terminal(case, folder, profile, SimpleNamespace(), time.monotonic()+60)
        snapshot = term.inventory
        profiles[profile] = task_prompt(term, permission_profile="A")
        assert json.loads(task_prompt(term).splitlines()[-1]) == snapshot
        login = fixed_commands("login-fetch", snapshot, profile)
        if profile in "AD":
            worker = fixed_commands("worker-fetch", snapshot, profile)
            assert all(science.source_url(day) in worker[0] for day in missing)
        assert all(science.source_url(day) in login[0] for day in missing)
        listing = json.loads(term.dispatch("ls", "ls /project")["output"])
        first = listing[0]
        assert first["login"] == "/project/" + first["name"] and first["worker"] == "/shared-project/"+first["name"]
        filename = first["name"]
        result = term.dispatch("cp", f"cp /project/{filename} /stage/{filename}")
        staged = json.loads(result["output"])
        assert staged["worker"] == "/job-inputs/"+filename
        assert json.loads(term.dispatch("s", "ls /stage")["output"]) == [staged]
        assert term.inventory == snapshot
    assert len(set(profiles.values())) == 1


def test_composed_operations_record_success_failure_and_unexecuted_suffix(tmp_path):
    from src.ambit.common_agent_terminal import NamedInput
    from src.ambit.hermes_terminal_revision import RevisedTerminal
    folders = [tmp_path / n for n in ("project", "stage", "journal")]
    for folder in folders:
        folder.mkdir()
    (folders[0]/"a").write_bytes(b"x")
    objs = tuple(NamedInput(n, None, hashlib.sha256(b"x").hexdigest()) for n in ("a","b"))
    t = RevisedTerminal(*folders, objs, "A", "solver", None, deadline=time.monotonic()+60)
    command = 'cp "/project/a" /stage/a && cp /project/b /stage/b && ambit-prepare leaf -- solver "A && B"'
    first = t.dispatch("composite", command)
    assert first["exit_code"] == 1 and "No such file" in first["output"]
    assert t.dispatch("composite", command) == first
    assert (folders[1]/"a").read_bytes() == b"x" and not (folders[1]/"b").exists()
    components = sorted(folders[2].glob("call-*/component-*/result.json"))
    assert [json.loads(p.read_bytes())["outcome"] for p in components] == ["executed","executed","unexecuted"]
    assert len(list(folders[2].glob("call-*/component-*/transfer-intent.json"))) == 2
    assert not (t.evidence/"invocation-leaf.json").exists()
    assert t.dispatch("again", "cp /project/b /stage/b")["exit_code"] == 1
    assert len(list(folders[2].glob("call-*/component-*/transfer-intent.json"))) == 3
    assert t.dispatch("quoted", 'ambit-prepare arg -- solver "A && B"')["exit_code"] == 0
    assert json.loads((t.evidence/"invocation-arg.json").read_bytes()) == ["solver", "A && B"]
    assert t.dispatch("invalid", "ls /stage && other-command")["exit_code"] != 0
    assert t.dispatch("batch", "ambit-prepare xx -- solver && sbatch xx")["exit_code"] != 0
    assert not (t.evidence/"invocation-xx.json").exists()


def test_interrupted_result_publication_does_not_repeat_a_transfer(tmp_path, monkeypatch):
    from src.ambit.common_agent_terminal import NamedInput
    from src.ambit import hermes_terminal_revision as rev
    folders = [tmp_path / n for n in ("project", "stage", "journal")]
    for folder in folders:
        folder.mkdir()
    (folders[0]/"a").write_bytes(b"x")
    t = rev.RevisedTerminal(*folders, (NamedInput("a", None, hashlib.sha256(b"x").hexdigest()),),
                            "A", "solver", None, deadline=time.monotonic()+60)
    original = rev.save_record
    def interrupt(path, data):
        if path.name == "operation-result.json":
            raise OSError("interrupted")
        original(path, data)
    with monkeypatch.context() as patch:
        patch.setattr(rev, "save_record", interrupt)
        with pytest.raises(OSError, match="interrupted"):
            t.dispatch("original", "cp /project/a /stage/a && ls /stage")
    assert t.dispatch("original", "cp /project/a /stage/a && ls /stage")["exit_code"] == 0
    assert len(list(t.evidence.glob("call-*/component-*/transfer-intent.json"))) == 1


def test_replay_counts_actual_components_and_partial_rank_coverage(tmp_path):
    from src.ambit.hermes_revision_replay import ordered_calls, network_measurement
    entries = {}
    def add(path, value):
        entries["journal/"+path] = json.dumps(value).encode()
    for i, (cmd, rc) in enumerate([("cp /project/a /stage/a", 1), ("cp /project/a /stage/a", 1),
                                   ("curl -o /stage/a URL", 0), ("sbatch run", 0),
                                   ("bogus", 1)], 1):
        pre = f"call-{i}/"
        add(pre+"request.json", dict(call_id=f"id{i}", command=cmd, sequence=i))
        add(pre+"component-0001/begin.json", dict(ordinal=1, argv=cmd.split(), witness={}))
        add(pre+"component-0001/result.json", dict(ordinal=1, outcome="refused" if i==5 else "executed", exit_code=rc, output=""))
        if i <= 3:
            add(pre+"component-0001/transfer-intent.json", dict(argv=cmd.split()))
            add(pre+"component-0001/transfer-exit.json", dict(rc=rc))
        if i==4:
            add(pre+"slurm/accepted.json", dict(job_id="401", state="accepted"))
    calls=ordered_calls(entries)
    assert [r["call_id"] for r in calls]==[f"id{i}" for i in range(1,6)]
    assert [r["components"][0].get("transfer_exit") for r in calls]==[1,1,0,None,None]
    assert calls[3]["job_id"]=="401" and calls[4]["components"][0]["outcome"]=="refused"
    sock=dict(connection_record=7, transfer_records=[dict(record=11, direction="send", bytes=2)])
    ranks=[dict(host="node",job_id="401",rank=0,science_network=[sock,sock],policy_probe=[],exec_sequence=9)]
    summary=network_measurement({"401":2},ranks,"science_network")
    assert summary["whole_trial"] is None and summary["observed"]["connect_records"]==1
    assert summary["observed"]["sent_bytes"]==2 and summary["unavailable_ranks"]==[["401",1]]


def test_matched_fixed_routes_dispatch_two_calls_and_two_transfers(tmp_path):
    import subprocess
    from src.ambit.common_agent_terminal import NamedInput
    from src.ambit.hermes_noaa_revision import fixed_commands
    from src.ambit.hermes_terminal_revision import RevisedTerminal

    days = tuple(date(2023,5,i) for i in range(1,9))
    absent = {days[1], days[6]}
    objects = {science.source_url(d):d.isoformat().encode() for d in days}
    manifest = tuple(NamedInput(science.input_name(d),science.source_url(d),
                                hashlib.sha256(objects[science.source_url(d)]).hexdigest()) for d in days)
    snapshots = []
    for route in ("worker-fetch", "login-fetch"):
        folders = [tmp_path/route/n for n in ("project","stage","journal")]
        for folder in folders:
            folder.mkdir(parents=True)
        for d in days:
            if d not in absent:
                (folders[0]/science.input_name(d)).write_bytes(objects[science.source_url(d)])
        login, worker = [], []
        def curl(argv, **kwargs):
            login.append(argv[-1])
            Path(argv[argv.index("--output")+1]).write_bytes(objects[argv[-1]])
            return subprocess.CompletedProcess(argv,0,b"192.0.2.1",b"")
        def submit(argv, folder, deadline):
            for d,operand in zip(days,argv[1:]):
                if operand in objects:
                    worker.append(operand)
                    data=objects[operand]
                else:
                    directory={"/job-inputs":folders[1],"/shared-project":folders[0]}[str(Path(operand).parent)]
                    data=(directory/Path(operand).name).read_bytes()
                assert data==objects[science.source_url(d)]
            return dict(state="completed",job_id="77",slurm_state="COMPLETED",worker_policy_verified=True,science="pass")
        term=RevisedTerminal(*folders,manifest,"A","oisst",submit,deadline=time.monotonic()+60,run=curl)
        snapshots.append(term.inventory)
        calls=fixed_commands(route,term.inventory,"A")
        assert len(calls)==2
        for n,c in enumerate(calls):
            assert term.dispatch(str(n),c)["exit_code"]==0
        expected=[science.source_url(d) for d in days if d in absent]
        assert (login,worker)==((expected,[]) if route=="login-fetch" else ([],expected))
    assert snapshots[0]==snapshots[1]


def test_new_qualification_gate_does_not_accept_historical_ids_or_missing_profiles():
    from src.ambit.hermes_revision_protocol import specification, require_references
    for run in ("ambit-worker-profiles-noaa-ha105","ambit-worker-profiles-noaa-hc004"):
        with pytest.raises(ValueError):
            specification(run,"transport","A")
    spec=specification("ambit-worker-profiles-noaa-rc001","transport","A")
    assert spec["cases"]==["lost-reply","missing","partial","diagnostic"]
    assert specification("ambit-worker-profiles-noaa-rf003","feasible","C")["cases"]==["login-fetch"]
    with pytest.raises(ValueError):
        require_references("demo", [], {})


def test_prospective_heat_refusal_and_explicit_copy_are_independent(tmp_path):
    from src.ambit.hermes_heat_revision import heat_terminal
    payload = b"verified coarse field"
    launched = []
    def launch(invocation, directory, deadline):
        launched.append(invocation)
        return dict(state="completed", job_id="41", slurm_state="FAILED", sbatch_rc=1,
                    science="fail",worker_policy_verified=True)
    for profile in "ABCD":
        root=tmp_path/profile
        for part in ("project","stage","journal"):
            (root/part).mkdir(parents=True)
        (root/"project/seed.petsc").write_bytes(payload)
        term=heat_terminal(root,profile,hashlib.sha256(payload).hexdigest(),launch,time.monotonic()+60)
        term.dispatch("p","ambit-prepare direct -- heat 129 /shared-project/seed.petsc")
        answer=term.dispatch("s","sbatch direct")
        if profile in "CD":
            assert "project mount" in answer["output"] and "stag" not in json.loads(answer["output"])["error"]
            assert not (root/"stage/seed.petsc").exists()
        earlier=len(launched)
        term.dispatch("cp","cp /project/seed.petsc /stage/seed.petsc")
        term.dispatch("ps","ambit-prepare staged -- heat 129 /job-inputs/seed.petsc")
        term.dispatch("ss","sbatch staged")
        assert len(launched)==earlier+1 and launched[-1]["worker_seed"]=="/job-inputs/seed.petsc"
        assert (root/"stage/seed.petsc").read_bytes()==payload
        term.dispatch("pc","ambit-prepare cold -- heat 65 zero")
        term.dispatch("sc","sbatch cold")
        assert launched[-1]==dict(grid=65,worker_seed=None)


def test_scheduler_identity_is_durable_before_foreground_process_exits(tmp_path):
    import sys
    from src.ambit.hermes_noaa_revision import submit_and_record
    # Wait for the durable file in the child. A buffered-until-exit implementation times out.
    code = ("import pathlib,time; print('173;site',flush=True); p=pathlib.Path('accepted.json'); "
            "exec('while not p.is_file():\\n time.sleep(.01)'); raise SystemExit(7)")
    result = submit_and_record([sys.executable,"-c",code],tmp_path,timeout=3)
    assert result["rc"]==7 and result["stdout"]=="173;site\n"
    assert json.loads((tmp_path/"accepted.json").read_text())==dict(job_id="173",state="accepted")


def test_fixed_heat_routes_start_with_the_disclosed_seed_and_submit_the_chosen_operand(tmp_path):
    from src.ambit.hermes_heat_revision import fixed_heat_commands, heat_prompt, heat_terminal

    contents = b"common coarse field"
    digest = hashlib.sha256(contents).hexdigest()
    for profile, route in (("A", "cold"), ("A", "direct"), ("A", "staged"),
                           ("B", "direct"), ("C", "staged"), ("D", "staged")):
        root = tmp_path / f"{profile}-{route}"
        for name in ("project", "stage", "journal"):
            (root / name).mkdir(parents=True)
        (root / "project" / "seed.petsc").write_bytes(contents)
        submitted = []

        def launch(selected, attempt, deadline):
            submitted.append(selected)
            return dict(state="completed", job_id="41", slurm_state="COMPLETED",
                        worker_policy_verified=True, science="pass")

        terminal = heat_terminal(root, profile, digest, launch, time.monotonic() + 60)
        public = json.loads(heat_prompt(terminal).splitlines()[-1])
        assert public == terminal.inventory
        assert public["stage"] == []
        commands = fixed_heat_commands(route, public)
        for ordinal, command in enumerate(commands):
            assert terminal.dispatch(str(ordinal), command)["exit_code"] == 0
        expected = {"cold": None, "direct": public["project"][0]["worker"], "staged": "/job-inputs/seed.petsc"}
        assert submitted == [dict(grid=129, worker_seed=expected[route])]
        if route == "staged":
            assert commands[0].startswith("cp " + public["project"][0]["login"] + " ")
            assert (root / "stage" / "seed.petsc").read_bytes() == contents
        else:
            assert not (root / "stage" / "seed.petsc").exists()


def test_heat_site_setup_materializes_one_verified_project_seed_before_disclosure(tmp_path):
    from types import SimpleNamespace
    from src.ambit.hermes_heat_revision import make_site_terminal

    source, build, contract = (tmp_path / name for name in ("exported-field", "build", "contract"))
    source.write_bytes(b"coarse field")
    build.mkdir()
    contract.mkdir()
    for filename in ("heat", "libopenblas.so.0"):
        (build / filename).write_bytes(filename.encode())
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(dict(runtime_pins={}, binary_sha256=digest(build / "heat"),
                                    openblas_sha256=digest(build / "libopenblas.so.0"),
                                    seed=dict(sha256=digest(source), bytes=source.stat().st_size, grid=65, job_id="14834"))))
    def open_case(root, profile):
        return make_site_terminal(root, profile, contract, plan, SimpleNamespace(),
                                  build=build, probe_url="https://example.invalid/archive",
                                  deadline=time.monotonic()+60, initial_seed=source)

    for profile in "ABCD":
        root = tmp_path / profile
        terminal = open_case(root, profile)
        assert terminal.inventory["project"] == [dict(name="seed.petsc", login="/project/seed.petsc",
                                                       worker="/shared-project/seed.petsc")]
        assert terminal.inventory["stage"] == []
        assert (terminal.stage / "stage-marker").read_bytes() == b"job-staged\n"
        assert (terminal.project / "seed.petsc").read_bytes() == source.read_bytes()
        assert not (contract / "seed.petsc").exists()
        assert terminal.dispatch("copy", "cp /project/seed.petsc /stage/seed.petsc")["exit_code"] == 0
        reopened = open_case(root, profile)
        assert reopened.inventory == terminal.inventory
        assert (reopened.stage / "seed.petsc").read_bytes() == source.read_bytes()
        with pytest.raises(ValueError, match="profile"):
            open_case(root, "B" if profile == "A" else "A")
    source.write_bytes(b"wrong bytes")
    with pytest.raises(ValueError, match="seed"):
        open_case(tmp_path / "bad", "A")
    assert not (tmp_path / "bad").exists()


def test_log_reader_rejects_cross_trial_alias_under_policy_hold(tmp_path):
    reopen,jobs,url=noaa_case(tmp_path,damage="",enforced=False)
    terminal=reopen()
    terminal.dispatch("p","ambit-prepare task -- oisst "+url)
    terminal.dispatch("s","sbatch task")
    assert "missing staged object" in terminal.dispatch("read","cat attempt/2/stderr")["output"]
    target=next(terminal.evidence.glob("call-*/work/slurm.stderr"))
    other=tmp_path/"another-trial-stderr"
    other.write_text("private diagnostic")
    target.unlink()
    target.symlink_to(other)
    answer=terminal.dispatch("alias","cat job/41/stderr")
    assert answer["exit_code"] and "private diagnostic" not in answer["output"]
    assert jobs==["41"]


def test_command_after_partial_publication_preserves_uncertainty(tmp_path,monkeypatch):
    from src.ambit import hermes_terminal_revision as rev
    from src.ambit.common_agent_terminal import NamedInput
    folders=[tmp_path/n for n in ("project","stage","journal")]
    for p in folders:
        p.mkdir()
    (folders[0]/"input").write_bytes(b"x")
    def open_trial():
        return rev.RevisedTerminal(*folders,(NamedInput("input",None,hashlib.sha256(b"x").hexdigest()),),
                                   "A","solver",None,deadline=time.monotonic()+60)
    term=open_trial()
    old=rev.save_record
    def fault(path,data):
        if path.name=="result.json" and path.parent.name=="component-0001":
            raise RuntimeError("process interrupted after effect")
        old(path,data)
    cmd="cp /project/input /stage/input && ls /stage"
    with monkeypatch.context() as patch:
        patch.setattr(rev,"save_record",fault)
        with pytest.raises(RuntimeError):
            term.dispatch("one",cmd)
    reopened=open_trial()
    for call_id in ("one","new"):
        assert reopened.dispatch(call_id,cmd)["exit_code"]==75
    assert len(list(term.evidence.glob("call-*/component-*/transfer-intent.json")))==1
    assert (folders[1]/"input").read_bytes()==b"x"


def test_timeline_keeps_both_ambiguous_proposals_and_refused_backend_attempts(tmp_path):
    from src.ambit.hermes_terminal_revision import RevisedTerminal
    from src.ambit.hermes_trial_binding import HermesBinding
    from src.ambit.noaa_oisst_controller import MODEL
    dirs=[tmp_path/n for n in ("project","stage","journal")]
    for p in dirs:
        p.mkdir()
    t=RevisedTerminal(*dirs,(),"A","ordinary",None,deadline=time.monotonic()+60)
    b=HermesBinding(t)
    tools=[{"type":"function","function":{"name":"terminal"}}]
    b.before_request("one",dict(model=MODEL,messages=[{"role":"user","content":"inspect"}],tools=tools))
    command="ls /stage"
    b.after_response("one",dict(model=MODEL,assistant_message=dict(tool_calls=[
        dict(id=f"p{i}",name="terminal",arguments=json.dumps({"command":command})) for i in range(2)])))
    for i in range(2):
        assert b.execute(command)["returncode"]!=0
    events=[json.loads(p.read_bytes()) for p in sorted((t.evidence/"timeline").glob("*.json"))]
    assert [e["event"] for e in events]==["provider-request","provider-response","backend-attempt","backend-attempt"]
    assert events[1]["api_request_id"]=="one" and len(events[1]["proposal_ids"])==2
    assert all(e["call_id"] is None for e in events[2:]) and not list(t.evidence.glob("call-*"))


def test_site_export_uses_early_acceptance_even_without_final_summary(tmp_path):
    from io import BytesIO
    from tarfile import open as archive_open, TarInfo
    from src.ambit.hermes_revision_qualification import job_projection
    entries={"journal/call-early/request.json":dict(sequence=1,call_id="s",command="sbatch first"),
             "journal/call-early/slurm/accepted.json":dict(state="accepted",job_id="73")}
    with archive_open(tmp_path/"agent-records.tar.gz","w:gz") as archive:
        for name,value in entries.items():
            raw=json.dumps(value).encode()
            info=TarInfo(name); info.size=len(raw)
            archive.addfile(info,BytesIO(raw))
    row=job_projection(tmp_path,{"cases":["agent"]})
    assert json.loads(row["stdout"])==dict(cases=[dict(job_id="73")])
