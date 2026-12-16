import json
from pathlib import Path
import pytest
from prepare import qualification_candidate, REPO, LIFECYCLE_PIN
from operator_status import verify_operators, HOSTS


def test_candidate_reconciles_base_profile_with_approved_dispatch(tmp_path):
    helper = REPO/'src/ambit/isc_campaign_trial_lifecycle.py'
    candidate = qualification_candidate(helper)
    assert candidate['trial_lifecycle_sha256'] == LIFECYCLE_PIN
    alternate = tmp_path/helper.name
    alternate.write_bytes(helper.read_bytes()+b'\n')
    with pytest.raises(ValueError,match='lifecycle'):
        qualification_candidate(alternate)


def test_failed_operator_reports_host_and_first_failure(tmp_path):
    for host in HOSTS:
        reply = dict(rc=1,stderr='ValueError: Unverified campaign helper: isc_campaign_trial_lifecycle') if host.endswith('node2') else dict(rc=0)
        (tmp_path/(host+'-operator.json')).write_text(json.dumps(reply))
    with pytest.raises(ValueError,match='node2.*isc_campaign_trial_lifecycle'):
        verify_operators(tmp_path)
