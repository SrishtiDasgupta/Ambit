"""Extract the pinned E902 request/response witness for the second-harness check."""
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


def extract(archive, output):
    if sha(archive.read_bytes()) != ARCHIVE:
        raise ValueError("the E902 archive does not match the reviewed pin")
    with tarfile.open(archive, "r:gz") as opened:
        members = {member.name:member for member in opened if member.isfile()}

        def raw(name):
            return opened.extractfile(members[name]).read()

        def get(name):
            return json.loads(raw(name))

        effective = get("journal/effective-tools.json")
        rows = []
        for name in sorted(members):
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
    if len({row["call_id"] for row in rows}) != len(rows):
        raise ValueError("provider call identity was reused")
    output.write_text(json.dumps(dict(endpoint=ENDPOINT, model=MODEL, tool_schema=effective,
        captured_provider_tool_call_count=len(rows), examples=rows), indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    extract(*(Path(p) for p in sys.argv[1:]))
