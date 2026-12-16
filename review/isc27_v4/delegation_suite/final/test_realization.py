from pathlib import Path
import pytest
from window_report import storage_samples, combined


def test_storage_inventory_is_complete():
    samples = storage_samples(Path(__file__).with_name('prequal-storage-check.log').read_text())
    assert len({s['host'] for s in samples}) == 19
    with pytest.raises(ValueError):
        storage_samples('')


def test_missing_tag_preserves_v4_and_conflicting_tag_stays_unknown():
    yes = dict(value='A', refs=['v4'])
    missing = dict(unknown_cause='no eligible environment tag', refs=['env'])
    assert combined(yes, missing) == yes
    assert combined(yes, dict(value='B',refs=['tag']))['unknown_cause'] == 'conflicting tags'
