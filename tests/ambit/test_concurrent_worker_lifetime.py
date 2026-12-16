from pathlib import Path
import time
import pytest
from src.ambit.isc_worker_lifetime import JobProcesses, notice_destination

@pytest.mark.parametrize('count', [2, 3])
def test_worker_lifetimes_overlap(tmp_path, count):
    def capture(job):
        (tmp_path / job).touch()
        until = time.monotonic() + 3
        while len(list(tmp_path.iterdir())) < count:
            if time.monotonic() > until:
                raise TimeoutError('another capture did not start')
            time.sleep(.01)
    with JobProcesses() as workers:
        for index in range(count):
            workers.start(str(index), capture, str(index))

def test_failed_capture_is_visible():
    def failed():
        raise ValueError('control failure')
    with pytest.raises(RuntimeError, match='job 3'):
        with JobProcesses() as workers:
            workers.start('3', failed)

def test_only_route_to_enrolled_job(tmp_path):
    for job in ('1', '2'):
        (tmp_path / ('job-' + job)).mkdir(mode=0o700)
        (tmp_path / ('job-' + job) / 'enrolled').touch()
    assert notice_destination(tmp_path, 1) == tmp_path/'job-1'/'notices'
    assert notice_destination(tmp_path, 2) == tmp_path/'job-2'/'notices'
    assert notice_destination(tmp_path, 3) is None
