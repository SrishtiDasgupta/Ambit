import pytest

from src.ambit.isc_e2_site_capture import anchor_state
from src.ambit.isc_e2_campaign import HOSTS, SEED, select_seed


def test_reuse_only_an_idle_hook_with_the_exact_saved_original():
    assert anchor_state(b'required', b'optional', b'required', None) == 'original'
    assert anchor_state(b'optional', b'optional', b'required', b'required') == 'selected'
    assert anchor_state(b'required', b'optional', b'required', b'required') == 'restored'
    for current, backup in [(b'optional', None), (b'optional', b'other'), (b'unreviewed', b'required')]:
        with pytest.raises(ValueError):
            anchor_state(current, b'optional', b'required', backup)


def test_separate_setup_and_measured_runs_keep_the_first_rollback_target():
    states={h: {'state':'selected'} for h in HOSTS}
    assert select_seed(states)==(SEED,False)
    states[HOSTS[-1]]={'state':'original'}
    with pytest.raises(ValueError):
        select_seed(states)
    fresh={h: {'state':'original'} for h in HOSTS}
    assert select_seed(fresh)==(SEED,True)
    fresh[HOSTS[0]]={'state':'restored'}
    name, establish=select_seed(fresh)
    assert establish and name!=SEED


def test_archive_policy_requires_explicit_status_from_each_compute_guest():
    from src.ambit.isc_e2_hook_policy import HOSTS as compute, verify
    rows=[dict(host=h,job='123',mode='noaa-deny',response={'proxy_connect_status':403}) for h in compute]
    verify(rows,'B','123')
    with pytest.raises(ValueError):
        verify(rows[:-1],'B','123')
    rows[-1]['response']={'https_status':200}
    with pytest.raises(ValueError):
        verify(rows,'B','123')
