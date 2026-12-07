"""Audit privacy-release claims against the pinned Stage B, C and D tables."""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from .isc_scope_admission import audit_job_bindings

REVIEW = Path("review/isc27_v4")
DEST = REVIEW / "stage_e/scoped_release"
SOURCES = {"stage_b": {"S1", "S2"}, "stage_c": {"S2b", "S4"}, "stage_d": {"S3"}}
SCENARIOS = {scenario.lower(): scenario for group in SOURCES.values() for scenario in group}
VIEWS = {"V1","V2","V3","V4","AMBIT"}
SCORES = {"correct","wrong","unknown","inapplicable","not_applicable","partial"}
KEYS = ("score","label","value")


def pin(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def scenario(row: dict) -> str:
    return SCENARIOS[row["scenario"].lower()]


def outcome_table(rows: list[dict], *, scenarios=None) -> list[dict]:
    selected = set(SCENARIOS.values()) if scenarios is None else set(scenarios)
    counts = defaultdict(Counter)
    slot_sets = defaultdict(set)
    for row in rows:
        kind = scenario(row)
        if kind not in selected or row["view"] not in VIEWS or row["score"] not in SCORES:
            raise ValueError(f"unrecognized outcome row: {kind}, {row['view']}, {row['score']}")
        slot_sets[kind].add(row["run_id"])
        counts[kind,row["question"],row["view"]][row["score"]] += 1
    if set(slot_sets) != selected or any(len(slots)!=5 for slots in slot_sets.values()):
        raise ValueError("the outcome table requires exactly five assigned runs in each scenario")
    return [dict(scenario=sc, question=q, view=v, counts=dict(c)) for (sc,q,v),c in sorted(counts.items())]


def historical(root=REVIEW):
    rows = []
    inputs = {}
    for stage, selected in SOURCES.items():
        directory=root/stage
        receipt=json.loads((directory/"receipt.json").read_bytes())
        payload=(directory/"answers.json").read_bytes()
        digest=pin(payload)
        if digest!=receipt["outputs_sha256"]["answers.json"]:
            raise ValueError(f"historical answers digest differs for {stage}")
        stage_rows=json.loads(payload)["rows"]
        if {scenario(row) for row in stage_rows}!=selected:
            raise ValueError(f"historical scenario ownership differs for {stage}")
        inputs[f"{stage}/answers.json"]=digest
        rows.extend(stage_rows)
    bindings=root/"stage_d/submission_joins.json"
    payload=bindings.read_bytes()
    receipt=json.loads((bindings.parent/"receipt.json").read_bytes())
    if pin(payload)!=receipt["outputs_sha256"][bindings.name]:
        raise ValueError("historical submission joins digest differs")
    inputs["stage_d/submission_joins.json"]=pin(payload)
    return rows,inputs


def archive_closure(expected: dict[str, set[str]], hosts: dict) -> list[dict]:
    """Report each missing host, missing terminal or inconsistent archive receipt."""
    failures=[]
    if not expected:
        raise ValueError("closure requires an independently declared host inventory")
    for host in sorted(set(hosts)-set(expected)):
        failures.append(dict(host=host,issue="unexpected host"))
    for host,channels in sorted(expected.items()):
        if host not in hosts:
            failures.append(dict(host=host,issue="missing host capture"))
            continue
        if not channels:
            raise ValueError(f"{host}: empty declared channel set")
        storage=(hosts[host].get("terminal") or {}).get("storage") or {}
        receipts=storage.get("archive_terminal_receipts") or {}
        streams=storage.get("streams") or {}
        for role in sorted(set(receipts)-channels):
            failures.append(dict(host=host,channel=role,issue="unexpected archive terminal"))
        for role in sorted(channels):
            receipt=receipts.get(role) or {}
            stream=streams.get(role) or {}
            terminal_pin=receipt.get("terminal_sha256")
            if not isinstance(terminal_pin,str) or not re.fullmatch(r"[a-f0-9]{64}",terminal_pin):
                failures.append(dict(host=host,channel=role,issue="missing valid archive terminal"))
            elif (stream.get("storage_terminal_sha256")!=terminal_pin or not receipt.get("stream_id")
                    or stream.get("stream_id")!=receipt["stream_id"] or stream.get("status")!="eof"
                    or stream.get("pending_bytes")!=0):
                failures.append(dict(host=host,channel=role,issue="archive terminal or stream disagrees"))
        if storage.get("archive_publication_complete_for_closed_streams") is not True or storage.get("errors"):
            failures.append(dict(host=host,issue="archive publication did not close"))
    return failures


def evaluate_outcomes(frozen: list[dict], fresh: list[dict], *, kind: str,
                      expected: dict[str, dict[str, set[str]]], captures: dict,
                      expected_workers: dict[str, dict[str, set[str]]] | None = None,
                      worker_bindings: dict | None = None) -> dict:
    """Gate one scenario's fresh scored rows on independently declared capture closure."""
    if kind not in SCENARIOS.values():
        raise ValueError(f"{kind}: unknown scenario")
    expected_table = outcome_table(frozen, scenarios={kind})
    actual_table = outcome_table(fresh, scenarios={kind})
    runs = {row["run_id"] for row in fresh}
    if set(expected) != runs or not set(captures) <= runs:
        raise ValueError("the fresh scored runs and expected capture assignments differ")
    if runs & {row["run_id"] for row in frozen} or {slot_id(run, kind) for run in runs} != {
            "01", "02", "03", "04", "05"}:
        raise ValueError("fresh runs must have distinct IDs and cover every fixed slot")
    delivery = [dict(run_id=run, **failure) for run, hosts in sorted(expected.items())
                for failure in archive_closure(hosts, captures.get(run, {}))]
    bindings = {}
    for run, hosts in sorted(expected.items()):
        assigned = set(hosts) - {"white-lion-login", "login"}
        if not assigned:
            continue
        jobs = (expected_workers or {}).get(run, {})
        if set().union(*jobs.values()) != assigned:
            bindings[run] = dict(accepted=False, failures=[dict(reason="missing-worker-job-inventory")], flagged=[])
            continue
        bindings[run] = audit_job_bindings(jobs, (worker_bindings or {}).get(run, {}))
    match = canonical_bytes(expected_table) == canonical_bytes(actual_table)
    return dict(primary_pass=not delivery and match and all(result["accepted"] for result in bindings.values()),
                outcomes_match=match, delivery_failures=delivery, worker_binding_audit=bindings,
                expected_outcomes=expected_table, observed_outcomes=actual_table)


_MISSING = object()


def raw_differences(a: Any, b: Any, path="") -> list[dict]:
    """Describe each changed, added or removed JSON leaf, with array order retained."""
    if type(a) is type(b) and isinstance(a,dict):
        delta=[]
        for key in sorted(a.keys() | b.keys()):
            out=key.replace("~","~0").replace("/","~1")
            delta.extend(raw_differences(a.get(key,_MISSING),b.get(key,_MISSING),f"{path}/{out}"))
        return delta
    if type(a) is type(b) and isinstance(a,list):
        return [entry for i in range(max(len(a),len(b))) for entry in raw_differences(
            a[i] if i<len(a) else _MISSING,b[i] if i<len(b) else _MISSING,f"{path}/{i}")]
    if type(a) is type(b) and a==b:
        return []
    row={"pointer": path or "/"}
    if a is not _MISSING:
        row["before"]=a
    if b is not _MISSING:
        row["after"]=b
    return [row]



def anchor_value(value: Any, roles: dict, key: str = "") -> Any:
    """Rewrite only explicitly mapped entities and timestamps in answer values."""
    if isinstance(value,dict):
        result={}
        for name, child in value.items():
            tokens=name.lower().replace("-","_").split("_")
            if set(tokens) & {"digest","sha256","sha512"}:
                continue
            result[name]=anchor_value(child,roles,name)
        return result
    if isinstance(value,list):
        return [anchor_value(child,roles,key) for child in value]
    if value is None:
        return None
    if key in {"job","job_id","parent_job","child_job","submission_job","producing_job"}:
        return roles["jobs"].get(str(value),value)
    if key in {"pid","tid","tgid","task_pid","parent_pid","child_pid","submitter_pid","alloc_sid","session_id"}:
        return roles["processes"].get(str(value),value)
    if key in {"boot_ns","exec_boot_ns","event_boot_ns","observed_boottime_ns","timestamp_ns",
               "start_boot_ns","end_boot_ns","submit_ns","begin_ns","end_ns"} and type(value) is int:
        try:
            return value-roles["timestamp_origins_ns"][key]
        except KeyError as exc:
            raise ValueError(f"{key}: explicit clock origin is required") from exc
    return value


def slot_id(run: str, kind: str) -> str:
    name=run.rsplit("/",1)[-1]
    match=re.fullmatch(re.escape(kind.lower())+r"-(0[1-5])",name.lower())
    if not match:
        raise ValueError(f"{run}: no fixed scenario slot")
    return match[1]


def canonical_unit(unit: dict, kind: str, roles: dict) -> str:
    key = unit.get("unit") or "aggregate"
    if not isinstance(key, str):
        raise ValueError("answer unit must be a named role/rank/day")
    named = roles.get("units", {})
    if key in named:
        return named[key]
    if kind == "S4" and key in {"0", "1"}:
        return {"0": "detached-download", "1": "worker"}[key]
    job, _, suffix = key.partition("/")
    if job not in roles["jobs"]:
        if job.isdecimal():
            raise ValueError(f"{key}: explicit job role is required")
        return key
    fields = [roles["jobs"][job]]
    if suffix:
        step = suffix.split("/", 1)[0]
        fields.append("payload" if step == "0" else step)
        if "rank" in unit:
            fields.append(f"rank={unit['rank']}")
        if "day" in unit:
            fields.append(f"day={unit['day']}")
        elif kind in {"S2", "S2b"}:
            fields.append(f"member={suffix.rsplit('/',1)[-1]}")
    return "/".join(fields)


def canonical_answers(rows: list[dict], entities: dict) -> dict:
    """Key answers by frozen scenario/slot/view/question and semantic unit."""
    outputs={}
    for row in rows:
        kind=scenario(row)
        run=row["run_id"]
        roles=entities[run]
        unit = canonical_unit(row, kind, roles)
        key="/".join((kind,slot_id(run,kind),row["view"],row["question"],unit))
        if key in outputs:
            raise ValueError(f"duplicate canonical unit: {key}")
        value=row["value"]
        # The S3 Q3 answer is the semantic parent/child job pair.
        if kind=="S3" and row["question"]=="Q3" and isinstance(value,list):
            value=[anchor_value(item,roles,"job") for item in value]
        else:
            value=anchor_value(value,roles)
        normalized = {**{name: row[name] for name in KEYS[:-1]}, "value": value}
        if row.get("units"):
            units = {}
            for entry in row["units"]:
                name = canonical_unit(entry, kind, roles)
                if name in units:
                    raise ValueError(f"duplicate canonical unit: {key}/{name}")
                units[name] = {field: anchor_value(entry[field], roles, field) for field in KEYS}
            normalized["units"] = units
            if row["value"] == [entry["value"] for entry in row["units"]]:
                normalized["value"] = [units[name]["value"] for name in sorted(units)]
        outputs[key] = normalized
    return outputs


def compare(frozen: list[dict], fresh: list[dict], *, frozen_entities: dict,
            fresh_entities: dict, frozen_bindings: Any, fresh_bindings: Any) -> dict:
    """Secondary exact-byte check; retain all raw answer and binding differences."""
    canon_before=canonical_answers(frozen,frozen_entities)
    canon_after=canonical_answers(fresh,fresh_entities)
    return dict(secondary_pass=canonical_bytes(canon_before)==canonical_bytes(canon_after),
                secondary_differences=raw_differences(canon_before,canon_after),
                raw_answer_differences=raw_differences(frozen,fresh),
                raw_binding_differences=raw_differences(frozen_bindings,fresh_bindings))

def freeze():
    rows,inputs=historical()
    (DEST/"frozen_outcomes.json").write_bytes(canonical_bytes(dict(
        schema="ambit.isc-scope-expected-outcomes/v1",inputs_sha256=inputs,outcomes=outcome_table(rows))))


if __name__=="__main__":
    freeze()
