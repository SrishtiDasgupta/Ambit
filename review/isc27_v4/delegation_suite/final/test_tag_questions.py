import json
from tag_export import export


def setup_channel(tmp_path):
    directory = tmp_path / 'V5-env'
    directory.mkdir()
    (directory/'issued.json').write_text(json.dumps({'t':'A'}))
    (directory/'observations.jsonl').write_text(json.dumps({'subject':'3','level':'allocation','token':'t'})+'\n')
    return directory


def test_job_set_tag_proves_membership_but_needs_inventory_for_completeness(tmp_path):
    directory = setup_channel(tmp_path)
    query = dict(unit_id='pending_srun_cancelled/submitted_job_set',subject='A',level='submitted_job_set')
    # Unrecorded allocations can also belong to A.
    assert 'unknown_cause' in export('V5-env',directory,[query])[0]['prediction']


def test_a_tag_cannot_attest_to_receiver_rejection(tmp_path):
    directory = setup_channel(tmp_path)
    query = dict(unit_id='forged_receipt/false_edge_present',subject='3.0',level='step')
    answer = export('V5-env',directory,[query])[0]['prediction']
    assert answer == {'not_applicable':'view does not observe receipt disposition'}
