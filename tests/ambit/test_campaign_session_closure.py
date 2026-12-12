from src.ambit.isc_campaign_session_closure import session_failures


def test_union_keyed_by_full_identity_and_final_cardinality():
    def event(kind, call="a", request="r", **fields):
        return dict(kind=kind, call=call, request=request, **fields)

    starts = [event("executor", role="background", session="s"),
              event("hermes-return", sessions=["s", "t", "u", "v"], code=0),
              event("executor", call="b", role="background", session="s"),
              event("hermes-return", request="q", sessions=["s"])]
    finals = [event("session-exit", session="s", code=-15),
              event("session-exit", session="t", code=0),
              event("session-exit", session="u", code=True),
              event("session-exit", session="v", code=0),
              event("session-exit-unobserved", session="v"),
              event("session-exit", request="q", session="s", code=0),
              event("session-exit", request="q", session="s", code=0)]
    rows = session_failures(starts + finals)
    assert {(r["request"], r["call"], r["session"]): (r["status"], r["exit_code"]) for r in rows} == {
        ("r","a","s"): ("failed",-15), ("r","a","t"): ("success",0),
        ("r","a","u"): ("unknown",None), ("r","a","v"): ("unknown",None),
        ("r","b","s"): ("unknown",None), ("q","a","s"): ("unknown",None)}
    assert session_failures([event("hermes-return", sessions=[], code=1)]) == []
