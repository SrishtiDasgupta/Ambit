from src.ambit.isc_campaign_shell_site import uid_capture_scope


def test_capture_selected_by_scheduler_job_and_uid_alone():
    record = 'JobId=18 JobName=srun UserId=user_srishti(39200065) JobState=CONFIGURING'
    verdict = uid_capture_scope(record, '18', 39200065)
    assert verdict == {'job': '18', 'uid': 39200065, 'capture_eligible': True,
                       'reason': 'observed-uid', 'ownership': 'unevaluated'}
    for other in (record.replace('JobId=18','JobId=19'), record.replace('39200065','7'),
                  record + ' UserId=other(0)', record.replace('CONFIGURING','PENDING')):
        assert uid_capture_scope(other, '18', 39200065) is None
