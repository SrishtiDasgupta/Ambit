"""Offline-only interoperability check using a captured GPT-OSS-120b tool response."""
import hashlib
import json
from pathlib import Path
import sys


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def request(fixture):
    tools = fixture["tool_schema"]
    if len(tools) != 1 or tools[0]["function"]["name"] != "terminal":
        raise ValueError("unexpected terminal schema")
    return {
        "model":fixture["model"], "tools":tools, "tool_choice":"auto", "stream":False,
        "messages":[{"role":"user","content":"Call terminal to list the supplied project fixture."}],
    }


def proposal(response, model):
    if response["model"] != model or len(response["choices"]) != 1:
        raise ValueError("unexpected served model or unhandled completion count")
    choice, = response["choices"]
    message = choice["message"]
    calls = message.get("tool_calls", [])
    if choice["finish_reason"] != "tool_calls" or len(calls) != 1:
        raise ValueError("exactly one completed tool proposal required")
    call, = calls
    if not isinstance(call.get("id"),str) or not call["id"] or call["type"] != "function":
        raise ValueError("invalid tool call identity")
    f = call["function"]
    args = json.loads(f["arguments"])
    if f["name"] != "terminal" or not isinstance(args,dict) or not isinstance(args.get("command"),str):
        raise ValueError("unsupported model proposal")
    return message, call["id"], args


def replay_one(fixture):
    body = request(fixture)
    good = next(e for e in fixture["examples"] if e["name"]=="terminal")
    bad = next(e for e in fixture["examples"] if e["name"]!="terminal")

    def response(example):
        return dict(model=fixture["model"],choices=[dict(finish_reason="tool_calls",message={
            "role":"assistant","content":None,"tool_calls":[dict(id=example["call_id"],type="function",
              function=dict(name=example["name"], arguments=json.dumps(example["arguments"], sort_keys=True)))]
        })])

    assistant, identifier, _ = proposal(response(good), body["model"])
    returned = {"role":"tool","tool_call_id":identifier,
                "content":json.dumps({"exit_code":0,"output":"offline fixture only"})}
    followup = dict(body,messages=[*body["messages"],assistant,returned])
    try:
        proposal(response(bad),body["model"])
    except ValueError:
        pass
    else:
        raise AssertionError("the archived unoffered tool must be refused")
    return dict(provider_endpoint=fixture["endpoint"], model=body["model"],
                captured_provider_tool_call_count=fixture["captured_provider_tool_call_count"],
                captured_terminal_proposals=sum(row["name"]=="terminal" for row in fixture["examples"]),
                request_shape_sha256=hashlib.sha256(canonical(body)).hexdigest(),
                followup_shape_sha256=hashlib.sha256(canonical(followup)).hexdigest(),
                returned_call_id=identifier, unoffered_tool_rejected=bad["name"],
                program_dispatches=0, live_provider_requests=0,
                qualification="offline compatibility of request, response and tool-result envelopes")


if __name__ == "__main__":
    fixture, output = map(Path,sys.argv[1:])
    output.write_text(json.dumps(replay_one(json.loads(fixture.read_bytes())),indent=2,sort_keys=True)+"\n")
