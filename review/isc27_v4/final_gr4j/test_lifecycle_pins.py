import json
import pytest
from prepare_dispatch import check_lifecycle


def test_reject_stale_effective_worker_pin(tmp_path):
    import hashlib
    helper=tmp_path/'isc_campaign_trial_lifecycle.py'
    helper.write_bytes(b'corrected')
    pin=hashlib.sha256(helper.read_bytes()).hexdigest()
    candidate={'capture_scope':'observed-uid','trial_lifecycle_sha256':pin}
    check_lifecycle(helper,pin,candidate,[{},{}])
    with pytest.raises(ValueError):
        check_lifecycle(helper,pin,candidate,[{},dict(trial_lifecycle_sha256='old')])
    with pytest.raises(ValueError):
        check_lifecycle(helper,'old',candidate,[{},{}])
