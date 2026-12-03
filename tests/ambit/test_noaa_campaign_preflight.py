from pathlib import Path
from collections import Counter

import pytest

from scripts.prepare_hermes_revision_block import fresh_assignments


def test_new_noaa_campaign_uses_runbook_order_and_unique_ids(tmp_path):
    result = [fresh_assignments(block, tmp_path) for block in range(1, 11)]
    assert ["".join(row["profile"] for row in block) for block in result] == [
        "BACD", "ABDC", "DCAB", "CDBA", "DBAC", "CABD", "ACDB", "BDCA", "DBCA", "BADC"
    ]
    ids = [row["run_id"] for block in result for row in block]
    assert len(set(ids)) == 40
    assert Counter(row["profile"] for block in result for row in block) == dict.fromkeys("ABCD", 10)
    assert ids[0].endswith("rm005") and ids[-1].endswith("rm044")


def test_new_noaa_campaign_rejects_existing_slot(tmp_path: Path):
    (tmp_path / "ambit-worker-profiles-noaa-rm005").mkdir()
    with pytest.raises(ValueError, match="already exists"):
        fresh_assignments(1, tmp_path)
