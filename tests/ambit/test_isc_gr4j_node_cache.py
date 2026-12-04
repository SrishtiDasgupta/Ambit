from src.ambit.isc_gr4j_node_cache import CASES, NODES, install_if_missing, stale_node


def test_cache_create_only_when_missing(tmp_path):
    forcing = tmp_path / "forcing.dly"
    assert install_if_missing(forcing, b"old")
    assert not install_if_missing(forcing, b"current")
    assert forcing.read_bytes() == b"old"


def test_stale_node_rotates_across_all_hosts():
    assert [stale_node(case) for case in CASES] == [*NODES, NODES[0]]
