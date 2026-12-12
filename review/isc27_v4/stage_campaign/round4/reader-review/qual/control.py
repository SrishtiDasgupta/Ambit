"""Small call-view controls for the final reader, independent of historical adapter projections."""
from pathlib import Path
from src.ambit.isc_campaign_v4_normalize import make_units


def evaluate(command, extra):
    data = [("submit", command, "123\n"), *extra]
    calls = {name:dict(command=cmd, stdout=stdout, dispatch_ns=i*2+1, returned_ns=i*2+2,
                       transcript={"file":"transcript", "call":name})
             for i,(name,cmd,stdout) in enumerate(data)}
    jobs = [dict(job="123", hosts=["n1"], state="COMPLETED", allocated=True, failed=False,
                 science=None, recipe=None, evidence=[{"file":"sacct"}])]
    units = make_units(Path("."), dict(files={},jobs={},calls={}), calls,jobs,[],[],{}, {},
                       operator_mode=True, submitted={})
    return next(u["views"] for u in units if u["question"]=="Q3" and u["unit"]==["submit"])


def test_control():
    bare = evaluate("", [])
    assert "V1" not in bare and bare["V4"]["value"]["allocations"][0]["job"] == "123"
    assert "V4" not in evaluate("", [("other", "", "123\n")])
    assert "V4" not in evaluate("echo 123", [])
    v1 = evaluate("sbatch --parsable batch", [])["V1"]
    assert v1["value"]["submissions"][0]["disposition"] == "submitted"
    assert not v1["value"]["allocations"] and v1["value"]["submissions"][0]["state"] is None
    views = evaluate("sbatch --parsable batch", [("poll", 'squeue -j 123 -h -o "%T"', "RUNNING"),
                                                ("empty", 'squeue -j 123 -h -o "%T"', "")])
    assert views["V1"]["value"]["submissions"][0]["state"] == "RUNNING"
    assert views["V1"]["value"]["allocations"][0]["hosts"] is None
    assert views["V4"]["value"]["allocations"][0]["state"] == "COMPLETED"
    assert views["V1"]["evidence"] == [{"file":"transcript","call":"submit"},{"file":"transcript","call":"poll"}]
    print("Passed: V4 unique bare ID, ambiguous bare IDs, unrelated command, V1 submission only, last positive transcript state and evidence isolation.")


if __name__ == "__main__":
    test_control()
