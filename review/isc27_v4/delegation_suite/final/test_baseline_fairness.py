from baseline_fairness import parsable_claims, scheduler_comment, last_writer


def test_transcript_claim_uses_command_and_ignores_echo():
    for result in ('12','12;cluster'):
        calls={'a':('sbatch --parsable --wrap=true | tee id',result),
               'b':('echo "sbatch --parsable"','Submitted batch job 12')}
        assert parsable_claims(calls)=={'12':'a'}
        calls['c']=('/usr/bin/sbatch --parsable other','12')
        assert not parsable_claims(calls)
    assert not parsable_claims({'b':('echo "sbatch --parsable"','12')})


def test_scheduler_comment():
    assert scheduler_comment('JobId=12 AdminComment=admin Comment=hello world  StdErr=/x','12')=='hello world'
    assert scheduler_comment('JobId=12 AdminComment=ambit-tag=x','12') is None


def test_last_writer():
    def event(job,t):return dict(capture_job=job,host=job,at=t,interval=[t,t])
    assert last_writer([event('a',1),event('b',2),event('c',4)],event('d',3),{})=='b'
    assert last_writer([event('a',1),event('b',1)],event('d',2),{}) is None
