import pytest

from deploy.ansible.files.noaa_oisst_archive_v01 import replay_directory


def test_retry_selects_a_fresh_directory_without_changing_the_exported_identity():
    assert replay_directory("obs-replay-example", "") == "obs-replay-example"
    assert replay_directory("obs-replay-example", "-r2") == "obs-replay-example-r2"
    for suffix in ("/other", "-r2/../foreign", "-r3"):
        with pytest.raises(ValueError):
            replay_directory("obs-replay-example", suffix)
