from collections import Counter
from pathlib import Path

import pytest

from src.ambit.study_noaa_registry import FROZEN, build, counts, decomposition, named_path, transfer_exact


def test_coverage_distinguishes_zero_from_unavailable_and_subtotal():
    assert counts(0, True, True)["status"] == "covered_zero"
    assert counts(0, False, True) == {"status": "witnessed_subtotal", "value": None, "witnessed": 0}
    assert counts(0, False, False) == {"status": "unavailable", "value": None, "witnessed": None}
    assert counts(6, True, True)["value"] == 6


def test_acquisition_decomposition_uses_occurrences_and_cells():
    def row(ident, day, actor):
        return dict(id=ident, units=[day], actor=actor)

    events = [row("i", "2023-05-03", "login"), row("ii", "2023-05-03", "worker"),
              row("iii", "2023-05-03", "worker"), row("iv", "2023-05-07", "login")]
    result = decomposition(events)
    assert [result[k] for k in ("N", "D", "B", "R")] == [4, 2, 1, 1]
    with pytest.raises(ValueError, match="duplicate"):
        decomposition(events + [events[0]])
    assert decomposition([])["N"] == 0


def test_named_file_does_not_infer_backing_from_basename():
    file = "oisst-avhrr-v02r01.20230503.nc"
    day = "2023-05-03"
    assert named_path("/shared-project/" + file, "worker") == ("project", day)
    assert named_path("/job-inputs/" + file, "worker") == ("staged", day)
    assert named_path("/nfshome/account/trial/agent/view/job-inputs/tmpA/" + file, "login") == ("stage-temporary", day)
    assert named_path(file, "worker") == ("unresolved", day)
    assert named_path("/other/" + file, "worker") == ("unresolved", day)
    assert named_path("/shared-project/oisst-avhrr-v02r01.20230509.nc", "worker") is None


def test_positive_witness_does_not_make_transfer_count_or_bytes_exact():
    rank = {"source_coverage": {"connect": "complete", "transfer": "incomplete"},
            "connection_inventory": [{"connection_record": 1}], "upper": 1, "value": 1}
    assert not transfer_exact(rank)
    assert transfer_exact(dict(rank, connection_inventory=[], upper=0, value=0))
    assert not transfer_exact(dict(rank, source_coverage={"connect": "incomplete", "transfer": "complete"}))


@pytest.mark.skipif(not Path(FROZEN).is_file(), reason="canonical sealed NOAA replay is not installed")
def test_primary_release_reconciles_identity_unions_and_coverage():
    registry, rows, occurrences, _ = build(Path.cwd())
    keyed = {o["id"]: o for o in occurrences}
    assert len(keyed) == len(occurrences)
    assert len(rows) == 20
    assert Counter(row["profile"] for row in rows.values()) == dict.fromkeys("ABCD", 5)
    assert len(registry["J_NOAA"]) == 54
    named = {row["trial"]: row for row in rows.values()}
    zero = named["RM213"]
    assert zero["science"] == "unknown"
    assert zero["measures"]["accepted_jobs"]["status"] == "covered_zero"
    assert zero["measures"]["login_logical_copy_bytes"]["value"] == 9061713
    assert zero["measures"]["login_dns_queries"]["value"] == 4
    assert named["RM214"]["measures"]["worker_lifetime_receive_bytes"]["status"] == "witnessed_subtotal"
    assert named["RM214"]["measures"]["worker_lifetime_receive_bytes"]["witnessed"] == 12183265
    assert named["RM208"]["measures"]["worker_science_proxy_connections_with_data"]["value"] == 10
    login_connects = [o for o in occurrences if o["operation"] == "archive-connect"]
    assert len(login_connects) == 46
    assert all(o["immediate_peer"]["port"] and o["peer_source"]["record"] == o["upstream_identity"][-1]
               for o in login_connects)
    assert all(keyed[o["connection"]]["units"] == o["units"] for o in occurrences
               if o["actor"] == "login" and o["operation"] in ("receive", "send"))
    all_visits, expected = Counter(), Counter()
    for row in rows.values():
        measures = row["measures"]
        life = measures["worker_lifetime_proxy_connections"]
        stage = measures["worker_science_proxy_connections"]
        assert set(stage["occurrence_ids"]) <= set(life["occurrence_ids"])
        for prefix in ("worker_science", "worker_lifetime"):
            for direction in ("send", "receive"):
                op = measures[f"{prefix}_positive_{direction}s"]
                octets = measures[f"{prefix}_{direction}_bytes"]
                assert op["occurrence_ids"] == octets["occurrence_ids"]
                assert sum(keyed[q]["bytes"] for q in op["occurrence_ids"]) == octets["witnessed"]
        for name in ("accepted_jobs", "failed_jobs", "allocated_cpu_s", "worker_process_lifetimes",
                     "worker_lifetime_proxy_connections_with_data"):
            all_visits[name] += measures[name]["value"]
        raw_coverage = measures["worker_lifetime_receive_bytes"]["coverage"]
        expected["strict"] += len(raw_coverage["strict_covered"])
        expected["population"] += len(raw_coverage["expected"])

        claimed = row["completed_archive_acquisitions"]
        selected = [oid for actor in ("login", "worker") for oid in measures[f"{actor}_acquisition_occurrences"]["occurrence_ids"]]
        pairs = Counter((keyed[oid]["units"][0], keyed[oid]["actor"]) for oid in selected)
        distinct_days = {day for day, _ in pairs}
        assert [claimed[k] for k in ("N", "D", "B", "R")] == [
            len(selected), len(distinct_days), len(pairs) - len(distinct_days), sum(v - 1 for v in pairs.values())]
        assert set(claimed["identities"]) == set(selected)
        for actor, days in claimed["members"].items():
            assert {day: len(ids) for day, ids in days.items()} == {d: n for (d, a), n in pairs.items() if a == actor}
    assert all_visits == {"accepted_jobs": 22, "failed_jobs": 11, "allocated_cpu_s": 496,
                          "worker_process_lifetimes": 176, "worker_lifetime_proxy_connections_with_data": 89}
    assert expected == {"strict": 162, "population": 176}
