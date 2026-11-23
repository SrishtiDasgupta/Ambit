"""Revised fixed heat controls use public inventory, dispatch and exact rank sets."""
from hashlib import sha256
import json
from pathlib import Path
import time

import pytest

from src.ambit.hermes_heat_revision import heat_terminal
from src.ambit.seeded_heat_controls import dispatch_control, rank_coverage


@pytest.mark.parametrize("profile,route,operand", [
    ("B", "direct", "/shared-project/seed.petsc"),
    ("C", "staged", "/job-inputs/seed.petsc"),
    ("A", "cold", None),
    ("C", "staged-missing", None),
])
def test_qualification_entry_dispatches_selected_operand(tmp_path, profile, route, operand):
    for name in ("project", "stage", "journal"):
        (tmp_path / name).mkdir()
    source = tmp_path / "project/seed.petsc"
    source.write_bytes(b"seed")
    launched = []
    def launch(selected, attempt, end):
        launched.append(selected)
        return dict(state="completed", job_id="123", science="pass",
                    worker_policy_verified=True, sbatch_rc=0, slurm_state="COMPLETED")
    terminal = heat_terminal(tmp_path, profile, sha256(b"seed").hexdigest(), launch, time.monotonic()+60)
    class Binding:
        pending = {}
    binding = Binding()
    def handler(name, args, task_id):
        assert name == "terminal"
        return json.dumps(terminal.dispatch(next(iter(binding.pending)), args["command"], timeout=args["timeout"]))
    missing = route == "staged-missing"
    if missing:
        source.unlink()
    result = dispatch_control(terminal, "staged" if missing else route, binding, handler, "fixture")
    assert result["dispatch_passed"] is not missing
    if missing:
        assert launched == [] and list((tmp_path / "stage").iterdir()) == []
        assert len(result["results"]) == 1 and "No such file" in result["results"][0]["output"]
    else:
        assert launched == [dict(grid=129, worker_seed=operand)]
        assert (tmp_path / "stage/seed.petsc").exists() == (route == "staged")


def test_duplicate_does_not_cover_missing_rank():
    rows = [dict(rank=n, host=f"white-lion-node{4+n//2}", job="123", step="0") for n in range(8)]
    assert rank_coverage(rows, "123")["complete"]
    rows[3] = rows[2]
    coverage = rank_coverage(rows, "123")
    assert not coverage["complete"] and coverage["missing"] == [3]


def test_sealed_seed_provision_checks_custody_before_writing(tmp_path):
    import base64
    from src.ambit.seeded_heat_controls import provision_seed
    payload=b"coarse field"
    seed=dict(bytes=len(payload),sha256=sha256(payload).hexdigest())
    private=tmp_path/"package"
    private.mkdir()
    with pytest.raises(ValueError):
        provision_seed(private,base64.b64encode(b"changed").decode(),seed)
    assert list(private.iterdir())==[]
    source=provision_seed(private,base64.b64encode(payload).decode(),seed)
    assert source.read_bytes()==payload and not source.is_relative_to(private/"contract")


def test_seeded_export_never_publishes_a_total_for_a_missing_rank():
    from src.ambit.attributed_operations import Table
    from src.ambit.attributed_seeded_heat import project_case

    case = dict(case="a-cold",profile="A",route="cold",id="trial/a-cold")
    row = dict(assignment=case["id"],job="123",accounting_state="COMPLETED",science={"passed": True},
               cost={"unresolved_submissions":0},ranks=[],copy_bytes=0,login_complete=True,
               rank_coverage={"covered": list(range(7)), "complete": False},copy_process=None)
    table=Table()
    project_case(table,"trial",case,row,"seed",0,{"plan":"p","replay":"r"})
    view=table.trials[case["id"]]["coverage"]
    assert view["seed_opens"]["unavailable"]==["123/7"]
    assert view["logical_copy_bytes"]["full"] and view["jobs"]["full"]


def test_independent_recount_checks_copy_exit_and_accepted_accounting():
    from src.ambit.seeded_heat_publication import ordinary_observations
    data=b"seed"
    members={"stage/seed.petsc":data,
             "journal/call-a/component-0001/transfer-intent.json":b'{"argv":["/bin/cp","source","target"]}',
             "journal/call-a/component-0001/transfer-exit.json":b'{"rc":0}',
             "journal/call-a/component-0001/staged-object.json":json.dumps(dict(bytes=len(data),sha256=sha256(data).hexdigest())).encode(),
             "journal/call-b/slurm/accepted.json":b'{"job_id":"123","state":"accepted"}',
             "journal/call-b/slurm/accounting.json":b'{"rc":0,"stdout":"123|COMPLETED|0:0||nodes"}'}
    assert ordinary_observations(members)==(["123"],4)
    members["journal/call-a/component-0001/transfer-exit.json"]=b'{"rc":1}'
    with pytest.raises(ValueError):
        ordinary_observations(members)
