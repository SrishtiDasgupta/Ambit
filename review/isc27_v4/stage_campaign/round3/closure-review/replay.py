"""Offline R2/R3 closure replay. Writes only the derived results.json beside this script."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys
import tarfile
import zipfile

HERE = Path(__file__).resolve().parent
CAMPAIGN = HERE.parents[1]
ROOT = next(parent for parent in HERE.parents if (parent / "src/ambit").is_dir())
sys.path.insert(0, str(ROOT))
from src.ambit.isc_campaign_session_closure import session_failures

CHECK = CAMPAIGN / "round1/handoff/closure.py"


def digest(data):
    return sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def fingerprint(data):
    return digest(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())


def audit(slot):
    packet = read(slot / "packet.json")
    raw = ROOT / "temp" / ("isc-campaign-shell-" + packet["capture_tag"])
    pins = packet["archive_sha256"]
    assert len(pins) == 5 and all(digest((raw / name).read_bytes()) == pin for name, pin in pins.items())
    closure = runpy.run_path(str(CHECK))["check"](raw)
    assert closure == read(slot / "closure.json")
    # Use this trial's packaged reader. The exported file is a local copy, so verify
    # journal content here without treating local filesystem permissions as live custody.
    package = raw / "controls.pyz"
    journal = raw / "operator-events.jsonl"
    rows = [json.loads(line) for line in journal.read_bytes().splitlines()]
    header = rows[0]
    with zipfile.ZipFile(package) as bundle:
        witness_code = bundle.read("src/ambit/isc_campaign_call_witness.py")
        receipt_code = bundle.read("src/ambit/isc_campaign_shell_receipts.py")
        assert b'args.get("background") is True or payload.get("exit_code") is None' in receipt_code
    auth = {"__name__": "archived_witness"}
    exec(compile(witness_code, "controls.pyz:isc_campaign_call_witness.py", "exec"), auth)
    events = [r["event"] for r in rows if r["record"] == "event"]
    assert header["record"] == "enroll" and header["trial"] == slot.name
    assert header["runtime_sha256"] == auth["RUNTIME_SHA256"]
    assert all((r["sender_pid"], r["sender_uid"]) == (header["pid"], header["uid"])
               for r in rows if r["record"] == "event")
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert [e["kind"] for e in events].count("finish") == 1 and events[-1]["kind"] == "finish"
    assert rows[-1] == dict(record="closed", complete=True, controller_rc=0)
    views = auth["witnessed_views"](events, host=header["host"], boot=header["boot"], complete=True)
    statuses = Counter(v["status"] for v in views.values())
    assert statuses == read(slot / "reader.json")["call_statuses"]
    sessions = []
    other_unknowns = []
    with tarfile.open(raw / "white-lion-login-evidence.tar.gz") as archive:
        def get(name):
            return json.load(archive.extractfile(name))
        groups = get("harness/shell-receipts.json")
        messages = get("harness/journal/hermes-outcome.json")["messages"]
        replies = {m["tool_call_id"]: m for m in messages if m["role"] == "tool"}
        returns = {r["tool_call_id"]: r for g in groups for r in g["records"] if r["event"] == "hermes-return"}
        native = [json.loads(l)["payload"] for l in archive.extractfile("replay/process/events.jsonl")]
        assert native[0]["boot_id"] == header["boot"] and native[0]["node_name"] == header["host"]
        names = set(archive.getnames())
        by_hash = defaultdict(list)
        for n in sorted(names):
            if "/wire-" in n and n.endswith("/request.json"):
                folder = n.rsplit("/", 1)[0]
                body = get(folder + "/request")
                for key in ("stream", "stream_options"):
                    body.pop(key, None)
                by_hash[fingerprint(body)].append(folder)
        provider = []
        for n in sorted(names):
            if "/provider-" in n and n.endswith("/request.json"):
                folder = n.rsplit("/", 1)[0]
                matches = by_hash.get(fingerprint(get(n)), [])
                error = folder + "/error.json"
                provider.append(dict(provider=folder, harness=get(error)["type"] if error in names else "response",
                                     wire_matches=matches, wire_terminals=[
                                         "response" if w + "/response.json" in names else "error" for w in matches]))
        wire_counts = Counter(w for p in provider for w in p["wire_matches"])
        unique_wire = (all(len(p["wire_matches"]) == 1 for p in provider)
                       and len(wire_counts) == closure["wire_requests"] and all(n == 1 for n in wire_counts.values()))
        for call, view in views.items():
            ret = returns[call]
            result = json.loads(ret["result"]) if isinstance(ret["result"], str) else ret["result"]
            if not view["sessions"]:
                if view["status"] == "unresolved":
                    other_unknowns.append(dict(call=call, tool=view["tool"], end_status=view["end_status"],
                                               code=view["exit_code"], action=ret["args"].get("action")))
                continue
            for sid in view["sessions"]:
                ex, = [e for e in events if e.get("call") == call and e["kind"] == "executor" and e.get("session") == sid]
                end, = [e for e in events if e.get("call") == call and e["kind"] == "hermes-return"]
                start, = [e for e in events if e.get("call") == call and e["kind"] == "dispatch"]
                assert start["args_sha256"] == auth["argument_digest"](ret["args"])
                assert result["pid"] == ex["pid"] and result["session_id"] == sid
                assert not start["background"] and result["exit_code"] == end["code"] == 0
                assert result["promoted_from_foreground"] and ret["args"]["timeout"] > 600
                assert not any(e["kind"].startswith("session-exit") and e.get("session") == sid for e in events)
                assert not any(r["event"].startswith("session-exit") and r.get("session_id") == sid
                               for g in groups for r in g["records"])
                lifetime = [r for r in native if (r.get("event_kind") == "fork" and r["event"]["child_pid"] == ex["pid"])
                            or (r.get("event_kind") == "exit" and r["event"]["pid"] == ex["pid"])]
                birth, death = lifetime
                assert birth["event_kind"] == "fork" and death["event_kind"] == "exit"
                assert ex["begin"] <= birth["common"]["boot_ns"] <= ex["boot_ns"] < death["common"]["boot_ns"]
                assert "exit_code" not in death["event"]
                manages = []
                for key, other in returns.items():
                    if other["tool"] != "process_manage" or other["args"].get("session_id") != sid:
                        continue
                    assert auth["argument_digest"](other["args"]) == views[key]["args_sha256"]
                    payload = json.loads(other["result"])
                    echoed = json.loads(replies[key]["content"])
                    assert (echoed.get("status"), echoed.get("exit_code")) == (payload.get("status"), payload.get("exit_code"))
                    manages.append(dict(call=key, action=other["args"]["action"], at=other["boot_ns"],
                                        session_status=payload.get("status"), returned_exit=payload.get("exit_code"),
                                        authenticated_manage_return_code=views[key]["exit_code"]))
                sessions.append(dict(call=call, session=sid, pid=ex["pid"], timeout_s=ret["args"]["timeout"],
                                     spawn_seq=ex["seq"], launch_return_seq=end["seq"], launch_return_code=end["code"],
                                     promoted=result["promoted_from_foreground"], authenticated_final=None,
                                     authenticated_call_status=view["status"], manage=sorted(manages,key=lambda m:m["at"]),
                                     native_fork_seq=birth["common"]["sequence"], native_exit_seq=death["common"]["sequence"],
                                     native_exit_boot_ns=death["common"]["boot_ns"], native_exit_fields=sorted(death["event"])))
    dispositions = session_failures(events)
    assert {(d["session"], d["call"], d["status"]) for d in dispositions} == {
        (s["session"], s["call"], "unknown") for s in sessions}
    assert bool(sessions) == ("missing background terminal disposition" in packet["stop_events"])
    return dict(trial=slot.name, tag=packet["capture_tag"], archive_sha256=pins,
                operator_journal_sha256=digest(journal.read_bytes()), controls_sha256=digest(package.read_bytes()),
                receipt_source_sha256=digest(receipt_code), witness_source_sha256=digest(witness_code),
                packet_sha256=digest((slot/"packet.json").read_bytes()), closure_reproduced=True, closure=closure,
                statuses=statuses, dispositions=dispositions, sessions=sessions, other_unresolved=other_unknowns, provider=provider,
                one_to_one_wire_reconciliation=unique_wire, science=read(slot/"science.json")["task_success"],
                jobs=packet["jobs_submitted"], recorded_stops=packet["stop_events"])


if __name__ == "__main__":
    slots = sorted(s for n in (2, 3) for s in (CAMPAIGN / f"round{n}").glob("h-v4-*-0?") if s.is_dir())
    assert len(slots) == 6
    results = [audit(slot) for slot in slots]
    (HERE / "results.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
