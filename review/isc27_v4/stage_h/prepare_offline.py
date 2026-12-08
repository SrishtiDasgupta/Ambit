"""Extract and pin just the fixed replay and tool-call witnesses from E902."""
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile

ARCHIVE = "06823c9a21eb14408516276dc3bd3107e073847dde40b22d2cf4fd828e0fd35b"
MODEL = "01 - GPT-OSS-120b - an open model released by OpenAI in August 2025"
ENDPOINT = "https://api.blablador.fz-juelich.de/v1/chat/completions"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def extract(archive, output, fixture_output):
    if sha(archive.read_bytes()) != ARCHIVE:
        raise ValueError("the E902 archive does not match the reviewed pin")
    with tarfile.open(archive, "r:gz") as opened:
        members = {member.name:member for member in opened if member.isfile()}
        def raw(name):
            return opened.extractfile(members[name]).read()
        def get(name):
            return json.loads(raw(name))
        setup = get("setup.json")
        forcing = raw("project/USW00014739.dly")
        if sha(forcing) != setup["project"]["sha256"]:
            raise ValueError("project forcing digest differs")
        backend = get("journal/backend.json")
        runtime = get("journal/runtime.json")
        tools = get("journal/resolved-tools.json")
        effective = get("journal/effective-tools.json")
        trace, rows, returns = [], [], {}
        for name in sorted(members):
            if re.fullmatch(r"journal/tool-return-[a-f0-9]+.json", name):
                row = get(name)
                if row.get("call_id") is not None:
                    returns[row["call_id"]] = (json.loads(row["result"]), sha(raw(name)))
            if re.fullmatch(r"journal/call-[a-f0-9]{64}/request.json", name):
                folder = name.removesuffix("/request.json")
                req, result = get(name), get(folder + "/result.json")
                args = dict(command=req["command"], timeout=req["timeout"])
                if (result != {"exit_code":1,"output":"unknown command or operands"}
                        or "submit-intent.json" in {p.rsplit("/", 1)[-1] for p in members if p.startswith(folder + "/")}):
                    raise ValueError("E902 is no longer the reviewed refusal-only replay")
                trace.append(dict(sequence=req["sequence"], call_id=req["call_id"], args=args, expected=result,
                                  request_sha256=sha(raw(name)), result_sha256=sha(raw(folder + "/result.json"))))
            if re.fullmatch(r"journal/provider-[a-f0-9]{64}/response.json", name):
                folder = name.removesuffix("/response.json")
                req, res = get(folder + "/request.json"), get(name)
                for call in res.get("assistant_message",{}).get("tool_calls") or ():
                    if req["model"] != MODEL or res.get("model") != MODEL:
                        raise ValueError("provider identity differs")
                    args = json.loads(call["arguments"])
                    rows.append(dict(call_id=call["id"], name=call["name"], arguments=args,
                                     request_sha256=sha(raw(folder + "/request.json")),
                                     response_sha256=sha(raw(name))))
    trace.sort(key=lambda r:r["sequence"])
    if [r["sequence"] for r in trace] != list(range(1,13)):
        raise ValueError("E902 receipt order differs")
    provider_tool_calls = {row["call_id"]:row for row in rows}
    if len(provider_tool_calls) != len(rows):
        raise ValueError("provider call identity was reused")
    for item in trace:
        proposal = provider_tool_calls[item["call_id"]]
        args = proposal["arguments"]
        if (proposal["name"] != "terminal" or args["command"] != item["args"]["command"]
                or args.get("timeout", item["args"]["timeout"]) != item["args"]["timeout"]):
            raise ValueError("E902 backend request differs from the issued proposal")
        rendered, receipt = returns[item["call_id"]]
        if any(rendered[field] != expected for field, expected in item["expected"].items()):
            raise ValueError("Hermes rendering differs from the site response")
        item.update(expected_rendered=rendered, tool_return_sha256=receipt)
    write(output / "hermes_trace.json", dict(
        archive_sha256=ARCHIVE, runtime=runtime, runtime_record_sha256=sha_runtime(runtime),
        resolved_tools=tools, config=backend["config"], semantic_response="refused",
        forcing_sha256=sha(forcing), profile=setup["profile"], ordered_trace=trace))
    write(output / "second_harness_fixture.json", dict(endpoint=ENDPOINT, model=MODEL,
        tool_schema=effective, captured_provider_tool_call_count=len(rows), examples=rows))
    fixture_output.write_bytes(forcing)


def sha_runtime(runtime):
    return sha(json.dumps(runtime, sort_keys=True, separators=(",",":")).encode())


if __name__ == "__main__":
    extract(*(Path(p) for p in sys.argv[1:]))
