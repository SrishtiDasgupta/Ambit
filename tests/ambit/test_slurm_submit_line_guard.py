import pytest
from src.ambit.isc_launcher_guard import batch_argument_status
from src.ambit.isc_campaign_v4_normalize import link_submissions


@pytest.mark.parametrize('args,line', [
    (['--wrap=printf hello; sleep 2'], 'sbatch --wrap=printf hello; sleep 2'),
    (['--job-name=a b','script'], 'sbatch --job-name=a b script'),
    (['/work/a b/input.sbatch'], 'sbatch /work/a b/input.sbatch'),
    (['/work/"quoted"/a\\b', ''], 'sbatch /work/"quoted"/a\\b '),
])
def test_slurm_2505_serialization(args,line):
    row = dict(filename='/usr/bin/sbatch',argv=['sbatch',*args],submitline=line)
    assert batch_argument_status(row) is None
    assert batch_argument_status(dict(row,submitline=line+'x')) == 'conflicting-submission-records'
    assert batch_argument_status(dict(row,argv_status='truncated')) == 'missing-or-truncated-launcher-arguments'


def test_guard_reason_survives_without_second_binding_attempt():
    _, _, rows, _ = link_submissions([{'job':'1'}],{'1':[]},{},[],[],
                                     guard_rejections={'1':['conflicting-submission-records']})
    assert rows[0]['status']=='unresolved'
    assert rows[0]['reason']=='conflicting-submission-records'
