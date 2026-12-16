from pathlib import Path
import pytest
from prepare import FreshCalls, fixture_budget

def test_all_windows_and_both_tag_arms():
    for w in 'ABCDEF':
        rows = fixture_budget(w,Path('/nfshome/ambit-projects/suite-1797423027045701000-'+w.lower()), FreshCalls(),Path('/etc/slurm/slurm.conf'))
        assert rows and max(row['upper_bound_bytes'] for row in rows) <= 900

def test_oversize_fixture_refused_before_dispatch():
    with pytest.raises(ValueError,match='900'):
        fixture_budget('C',Path('/'+'x'*901),FreshCalls(),Path('/etc/slurm/slurm.conf'))
