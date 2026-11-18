"""Actual pipe read-ahead, bounded memory, EOF and retained failure bytes."""
import os
import time

import pytest

from src.ambit.observer_pipe_buffer import CollectorPipeBuffer


def wait_for(predicate):
    deadline = time.monotonic() + 5
    while not predicate():
        if time.monotonic() >= deadline:
            raise AssertionError('pipe-buffer checkpoint timed out')
        time.sleep(.001)


def test_reader_drains_without_disk_consumer_and_never_exceeds_memory_budget():
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    os.set_blocking(producer, False)
    buffer = CollectorPipeBuffer(reader, maximum_bytes=65536)
    os.close(reader)
    sent = bytearray()
    try:
        deadline = time.monotonic() + 5
        while buffer.snapshot()['queued_bytes'] < 65536:
            assert time.monotonic() < deadline
            try:
                size = os.write(producer, b'x' * 4096)
                sent.extend(b'x' * size)
            except BlockingIOError:
                time.sleep(.001)
        snapshot = buffer.snapshot()
        assert snapshot['maximum_queued_bytes'] == snapshot['maximum_bytes'] == 65536
        # Stop consumption at the budget: a further finite pipe must also fill.
        while True:
            try:
                size = os.write(producer, b'y' * 4096)
                sent.extend(b'y' * size)
            except BlockingIOError:
                break
        os.close(producer)
        producer = -1
        received = bytearray()
        deadline = time.monotonic() + 5
        while True:
            assert time.monotonic() < deadline
            try:
                chunk = buffer.read()
            except BlockingIOError:
                time.sleep(.001)
                continue
            if not chunk:
                break
            received.extend(chunk)
        assert received == sent
        assert buffer.snapshot()['bytes_received'] == len(sent)
        assert buffer.snapshot()['end_of_stream_observed'] is True
        assert buffer.snapshot()['maximum_queued_bytes'] <= 65536
    finally:
        if producer >= 0:
            os.close(producer)
        buffer.close()


def test_failure_cleanup_stops_reader_and_returns_every_already_read_byte():
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    buffer = CollectorPipeBuffer(reader, maximum_bytes=65536)
    os.close(reader)
    try:
        os.write(producer, b'unchanged source bytes')
        wait_for(lambda: buffer.snapshot()['bytes_received'] == 22)
        assert buffer.take_tail() == b'unchanged source bytes'
        assert not buffer.thread.is_alive()
        assert buffer.snapshot()['retained_tail_bytes'] == 22
        buffer.close()
    finally:
        os.close(producer)
        buffer.close()


def test_many_small_pipe_reads_are_delivered_as_one_available_batch():
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    buffer = CollectorPipeBuffer(reader, maximum_bytes=65536)
    os.close(reader)
    chunks = [index.to_bytes(2, 'big') + b'x' * 1022 for index in range(64)]
    try:
        for index, chunk in enumerate(chunks):
            assert os.write(producer, chunk) == len(chunk)
            # The writer supplies its next chunk only after the actual reader
            # has accepted this one, forcing distinct small input chunks.
            wait_for(lambda: buffer.snapshot()['bytes_received'] == (index + 1) * 1024)
        assert buffer.snapshot()['queued_bytes'] == 65536
        assert buffer.read() == b''.join(chunks)
        assert buffer.snapshot()['queued_bytes'] == 0
    finally:
        os.close(producer)
        buffer.close()


def test_coalesced_read_splits_at_batch_bound_and_keeps_remainder_in_order():
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    buffer = CollectorPipeBuffer(reader, maximum_bytes=131072)
    os.close(reader)
    raw = b'a' * 40000 + b'b' * 40000
    try:
        offset = 0
        while offset < len(raw):
            offset += os.write(producer, raw[offset:])
        wait_for(lambda: buffer.snapshot()['queued_bytes'] == len(raw))
        assert buffer.read() == raw[:65536]
        assert buffer.snapshot()['queued_bytes'] == len(raw) - 65536
        assert buffer.read() == raw[65536:]
        assert buffer.snapshot()['bytes_received'] == len(raw)
        assert buffer.snapshot()['queued_bytes'] == 0
    finally:
        os.close(producer)
        buffer.close()


@pytest.mark.parametrize('budget', [0, True, 65535, 64 * 1024 * 1024 + 1])
def test_invalid_budget_is_refused_before_a_reader_is_started(budget):
    reader, producer = os.pipe()
    os.set_blocking(reader, False)
    try:
        with pytest.raises(ValueError):
            CollectorPipeBuffer(reader, maximum_bytes=budget)
    finally:
        os.close(reader)
        os.close(producer)
