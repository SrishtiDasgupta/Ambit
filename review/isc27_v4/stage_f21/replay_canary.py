"""Replay the preserved F2 canary decisions and recheck declared native dependencies."""
import hashlib
import json
from replay import HERE, ROOT, decide, load, submission_witnesses, decode_successful_exec_with_stdout
from src.ambit.isc_e1_native import dependency_check
from src.ambit.isc_e1a_binding import argv_fields

original = load(HERE.parent / "stage_f2/qualification.json")["captures"]
base = ROOT / "temp/isc-f21/f2-canary"
sources = []
pins = {}
for path in sorted(base.glob("*/success/events.jsonl")):
    data = path.read_bytes()
    pins[path.parent.parent.name] = hashlib.sha256(data).hexdigest()
    sources.append((load(path.parent.parent / "capture-profile.json")["observed_cgroup"],
                    list(submission_witnesses(decode_successful_exec_with_stdout(data)))))
assert len(sources) == 3
admitted = {}
rows = []
for number in range(1, 4):
    expected = original[f"white-lion-node{number}"]["decision"]
    job = expected["job"]
    binding = expected["binding"].copy()
    (scope, (_, event, output)), = [(s, w) for s, ws in sources for j, w in ws if j == job]
    assert event.sequence == binding["native_exec_sequence"] and event.boot_ns == binding["exec_boot_ns"]
    assert output.boot_ns == binding["write_boot_ns"] and scope == expected["source"]
    args = argv_fields(tuple(arg.decode() for arg in event.observed_argv))
    if number > 1:
        proof = binding["submission_evidence"]
        assert args["dependency"] == "afterok:" + expected["chain"][-2]
        disagreements, status = dependency_check({"dependency": None}, args["dependency"], proof)
        binding.update(disagreements=disagreements, dependency_status=status)
    actual = decide(job, [(scope, binding)], admitted)
    rows.append(dict(job=job, equal=actual == expected, native_dependency=args["dependency"]))
    admitted[job] = actual
assert all(r["equal"] for r in rows)
(HERE / "canary_replay.json").write_text(json.dumps(dict(rows=rows, streams=pins,
    scope="Retained F2 scheduler cross-check verdicts; fresh native issuer, dependency comparison and chain decisions."),
    indent=2) + "\n")
