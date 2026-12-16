import hashlib
import json
import pytest
from ledger import Ledger
from prepare_evidence import publish


def test_incomplete_ledger_cannot_publish_truth(tmp_path):
    plan = tmp_path / 'plan.json'
    plan.write_text(json.dumps({'calls':{}, 'label':'suite-test-b'}))
    path = tmp_path / 'suite-ledger.jsonl'
    with Ledger(path) as journal:
        journal.append('actor', 'direct-step.ack', {'body':'{}'})
    (tmp_path/'suite-ledger.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match='missing'):
        publish('B', plan, tmp_path)
    assert not (tmp_path/'truth.json').exists()
    assert not (tmp_path/'queries.json').exists()
