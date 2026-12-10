from src.ambit.study_historical_discrepancies import endpoint_match, file_match, j4_paths, tokens


def test_j4_uses_a_unique_bind_and_bare_alias_is_unknown():
    paths = ("/host/project/seed.petsc",)
    binds = ("/host/project:/shared-project:ro",)
    named = "heat 129 /shared-project/seed.petsc"
    assert file_match(j4_paths(paths, binds), named, tokens(named)) == "named"
    assert file_match(paths, named, tokens(named)) == "unknown-alias"
    conflicted = binds + ("/host/project:/staged:ro",)
    assert j4_paths(paths, conflicted) == paths


def test_endpoint_name_requires_the_explicit_port_to_match():
    names = {"repo.example.org"}
    assert endpoint_match("198.51.100.1", 443, "curl https://repo.example.org:443/file", names) == "named"
    assert endpoint_match("198.51.100.1", 443, "curl https://repo.example.org:8443/file", names) == "unnamed"
    assert endpoint_match("198.51.100.1", 443, "use 198.51.100.1:8443", names) == "unnamed"
    assert endpoint_match("198.51.100.1", 443, "curl https://repo.example.org/file", set()) == "unknown-alias"
