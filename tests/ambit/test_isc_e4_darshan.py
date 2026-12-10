import pytest

from src.ambit.isc_e4_darshan import posix_records, qualify_fixture


def test_nonmpi_fixture_uses_external_rank_and_keeps_failed_open_unknown():
    raw = "\n".join(f"POSIX\t0\t{rid}\t{counter}\t1\t/e4/{path}\t/e4\tnfs4"
                    for rid, path in enumerate(("shared", "rank-3"), 1)
                    for counter in ("POSIX_OPENS", "POSIX_READS", "POSIX_BYTES_READ"))
    result = qualify_fixture(3, raw, "")
    assert result["fixture_rank"] == 3
    assert result["supported"]
    assert not result["absent_path_has_posix_record"]
    assert all(record["rank"] == 0 for record in result["files"])
    assert not qualify_fixture(3, raw, "Warning: POSIX module contains incomplete data")["supported"]


def test_missing_and_conflicting_counters_are_distinct():
    raw = "POSIX\t-1\t1\tPOSIX_READS\t-1\t/e4/shared\t/e4\tnfs4"
    assert posix_records(raw, "")["files"][0]["counters"]["POSIX_READS"] is None
    with pytest.raises(ValueError, match="contradictory POSIX evidence"):
        posix_records(raw + "\n" + raw, "")
