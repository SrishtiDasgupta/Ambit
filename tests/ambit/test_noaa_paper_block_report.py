import pytest

from docs.ambit.figures.noaa_paper_block import rank_access, transfer_counts, slot_label


def test_rank_access_requires_exact_lifetime_and_submission():
    row = dict(id="r", call="submit", job="101", step="0", rank=2, operation="proxy-connect",
               actor="worker", outcome="observed", target={"peer": "127.0.0.1", "port": 80},
               process=dict(host="n", boot_id="b", pid=4, start_ticks=57))
    worker = dict(rank=2, job_id="101", input_sources={"day": "archive"},
                  process_begin=dict(host="n", boot_id="b", pid=4, start_ticks=57))
    assert rank_access([row], [worker], "submit", "101", "day") == ["r"]
    for field, value in (("job", "102"), ("call", "other"), ("step", "1"), ("rank", 1),
                         ("process", dict(row["process"], start_ticks=58))):
        assert rank_access([dict(row, **{field: value})], [worker], "submit", "101", "day") == []


def test_receive_counts_use_socket_parent_and_deduplicate_witnesses():
    r = dict(id="r", actor="login", operation="receive", outcome="success", unit="bytes",
             value=512, parents=["socket"], call="fetch", trial="t", process={"pid": 1})
    socket = dict(id="socket", call="fetch", trial="t", process={"pid": 1})
    others = [dict(r, id="unrelated", parents=["other"]), dict(r, id="empty", value=0)]
    assert transfer_counts([r, r, *others], socket) == ["r"]
    with pytest.raises(ValueError, match="identity"):
        transfer_counts([dict(r, call="other")], socket)


def test_route_grid_retains_missing_science_and_repeats_independently():
    assert slot_label({"state": "pending"}) == ("pending", "", "")
    assert slot_label({"state": "open"}) == ("open", "?", "?")
    closed = dict(state="closed", science="fail", plans=[], repeats=None)
    assert slot_label(closed) == ("No job", "?", "fail")
    plan = {"a": "project", "b": "archive"}
    assert slot_label(dict(closed, plans=[plan], repeats=2)) == ("PW", "+2", "fail")
    assert slot_label(dict(closed, plans=[plan, plan]))[0] == "2 jobs"
    assert slot_label(dict(closed, plans=[None]))[0] == "?"
