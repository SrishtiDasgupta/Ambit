import os
import pytest
import record_window


def test_acknowledgement_is_read_once_as_regular_file(tmp_path):
    ack = tmp_path / "response.ack"
    ack.write_bytes(b"answer")
    assert record_window.actor_bytes(ack, 6) == b"answer"
    with pytest.raises(ValueError):
        record_window.actor_bytes(ack, 5)


def test_collector_refuses_symlink_and_fifo_without_blocking(tmp_path):
    target = tmp_path / "private"
    target.write_bytes(b"operator data")
    link = tmp_path / "script-actor.jsonl"
    link.symlink_to(target)
    with pytest.raises((ValueError, OSError)):
        record_window.actor_bytes(link, 1024)
    fifo = tmp_path / "worker.ack"
    os.mkfifo(fifo)
    with pytest.raises(ValueError):
        record_window.actor_bytes(fifo, 1024)
