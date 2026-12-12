"""Background-session outcomes from an already authenticated single-trial event stream."""
from collections import defaultdict
from collections.abc import Iterable


def session_failures(events: Iterable[dict]) -> list[dict]:
    """Return one disposition per (request, originating call, session).

    Pass inner event payloads in the format of packet.py's records. An observed
    nonzero exit is a failed process with complete terminal evidence. An unknown
    disposition flags incomplete terminal evidence regardless of launch status.
    """
    launched = set()
    terminals = defaultdict(list)
    for event in events:
        origin = (event.get("request"), event.get("call"))
        kind = event["kind"]
        if kind == "executor" and event.get("role") == "background":
            launched.add((*origin, event.get("session")))
        elif kind == "hermes-return":
            launched.update((*origin, sid) for sid in event.get("sessions", []))
        elif kind in ("session-exit", "session-exit-unobserved"):
            terminals[(*origin, event.get("session"))].append(event)

    result = []
    for key in sorted(launched, key=repr):
        finals = terminals[key]
        code = None
        if all(isinstance(part, str) and part for part in key) and len(finals) == 1:
            final = finals[0]
            if final["kind"] == "session-exit" and type(final.get("code")) is int:
                code = final["code"]
        request, call, session = key
        result.append(dict(request=request, call=call, session=session, exit_code=code,
                           status="unknown" if code is None else "failed" if code else "success",
                           terminal_records=len(finals)))
    return result
