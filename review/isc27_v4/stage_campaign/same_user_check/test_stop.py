from review.isc27_v4.stage_campaign.readiness_round1.rounds import REQUIRED, report

def test_operator_signal_status_overrides_complete_harness_packet():
    schedule={flow:dict(workflow=flow,cohort='plain') for flow in ('noaa','gr4j','lammps')}
    rows=[dict(trial=key,**slot,setup_evidence='fixture',stop_events=[],jobs_submitted=[],termination='reported',
               task_success=None,controller_rc=0,controller_status_evidence='operator report',
               closure={name:dict(complete=True,evidence='record') for name in REQUIRED})
          for key,slot in schedule.items()]
    assert report(rows,schedule)['counts']
    rows[0]['controller_rc']=-15
    assert report(rows,schedule)['stop_review']['noaa']==['controller terminated by signal 15']
    del rows[0]['controller_rc']
    assert report(rows,schedule)['stop_review']['noaa']==['missing supervisor terminal status']
