import pytest
from src.ambit.isc_perf_p3b import archive_bandwidth


def test_bandwidth_uses_union_of_parallel_publications():
    segments = [dict(begin_ns=1,end_ns=1000000001,bytes=100),dict(begin_ns=500000001,end_ns=1500000001,bytes=200)]
    result = archive_bandwidth(segments,2000000000)
    assert result['active_publication_bytes_per_second']==200
    assert result['end_to_end_bytes_per_second']==150
    assert result['bytes']==300


def test_bandwidth_keeps_clock_resolution_explicit():
    result = archive_bandwidth([dict(begin_ns=5,end_ns=5,bytes=64)],1000000000)
    assert result['active_publication_bytes_per_second'] is None
    with pytest.raises(ValueError):
        archive_bandwidth([dict(begin_ns=5,end_ns=4,bytes=1)],100)
