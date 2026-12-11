"""Use the production reader and reporter on the exact operator control journals."""
import json
from pathlib import Path
import tempfile
import sys
from src.ambit.isc_campaign_v4_normalize import call_inventory
from review.isc27_v4.stage_campaign.readiness_round1.rounds import REQUIRED, report

four, killed=map(Path,sys.argv[1:])
with tempfile.TemporaryDirectory() as work:
    root=Path(work)
    calls=call_inventory(root,{'files':{},'calls':{}},operator_journal=four,trial_id=four.parent.name)[0]
    assert len(calls)==4 and all(v['executor_windows'] for v in calls.values())
    original=calls['call-0']
    group=dict(api_request_id='control',tool_call_id='call-0',executors=[],records=[
        dict(event=k,tool='terminal',api_request_id='control',tool_call_id='call-0',boot_ns=i,boot_id='false',
             host='other',args={'command':'different'},result={'exit_code':0}) for i,k in enumerate(('dispatch','hermes-return'),1)])
    (root/'shell-receipts.json').write_text(json.dumps([group]))
    manifest={'files':{'shell-receipts.json':{}},'calls':{'call-0':{'format':'hermes-shell'}}}
    replay=call_inventory(root,manifest,operator_journal=four,trial_id=four.parent.name)[0]['call-0']
    for k in ('dispatch_ns','returned_ns','executor_windows'):
        assert replay[k]==original[k] and k in replay['cross_check']
    assert 'argument_digest' in replay['cross_check']
    absent=call_inventory(root,manifest,operator_journal=root/'absent',trial_id='missing')[0]['call-0']
    assert absent['dispatch_ns'] is None and not absent['executor_windows']
    print(json.dumps(dict(operator_only_calls=len(calls),background=calls['call-2']['background_exits'],
                          receipt_disagreements=replay['cross_check'],missing_operator_status=absent['status'])))
closed=json.loads(killed.read_text().splitlines()[-1])
schedule={flow:dict(workflow=flow,cohort='plain') for flow in ('noaa','gr4j','lammps')}
# Only the controller status is under test; other fields are reporter fixtures.
packets=[dict(trial=k,**v,setup_evidence='fixture',stop_events=[],jobs_submitted=[],termination='control',
              task_success=None,controller_rc=0,controller_status_evidence='fixture',
              closure={x:dict(complete=True,evidence='fixture') for x in REQUIRED}) for k,v in schedule.items()]
packets[0].update(controller_rc=closed['controller_rc'],controller_status_evidence=str(killed))
out=report(packets,schedule)
assert not out['counts'] and out['stop_review']=={'noaa':['controller terminated by signal 15']}
print(json.dumps(dict(report_counts=out['counts'],stop=out['stop_review'])))
