from report_metrics import dependencies
from unlimited_accounting import matches


def test_scheduler_record_precedes_argv():
    assert dependencies('2','sbatch --dep=afterok:8 script',[dict(value='afterok:7(failed)',source='scontrol')],'argv')==[('7','scontrol')]
    assert dependencies('2','sbatch --depend afterok:8 script',[],'argv')==[('8','argv')]
    assert dependencies('2','sbatch script --dep=afterok:8',[],'argv')==[]


def test_short_job_under_enforced_ceiling():
    job=dict(partition='ambit',time_limit_raw='5',submission_time_limit=['5','5','20'])
    assert matches(job,20)
    assert not matches(dict(job,submission_time_limit=['5','5','30']),20)
    assert not matches(dict(job,time_limit_raw='21',submission_time_limit=['21','21','20']),20)


def test_unverified_ceiling_is_separate():
    from unlimited_accounting import ceiling_verdict
    assert ceiling_verdict(dict(partition='ambit',time_limit_raw='5',submission_time_limit=None),20)=='ceiling unverified'
    assert ceiling_verdict(dict(partition='ambit',time_limit_raw='21',submission_time_limit=['21','21','20']),20)=='setup deviation'
