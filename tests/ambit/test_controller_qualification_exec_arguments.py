from dataclasses import replace

import pytest

from src.ambit.controller_qualification_exec_arguments import child_argument_vectors, assess_arguments
from src.ambit.schemas.trusted_successful_exec import TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02
from src.ambit.storage.json_trusted_successful_exec import encode_trusted_successful_exec_stream
from tests.ambit.test_trusted_successful_exec import _sources


def records():
    _, original = _sources()
    vectors = (("/usr/bin/python3.10", "-c", "pass"), *child_argument_vectors())
    observations = []
    for index, vector in enumerate(vectors):
        raw = b"\0".join(arg.encode() for arg in vector) + b"\0"
        pid = 1234 if index == 0 else 1999 + index
        observations.append(replace(original[1], schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
            sequence=index + 1, exec_pid=pid, old_pid=pid, tgid=pid,
            argv=raw[:1024], argv_bytes_total=len(raw),
            argv_status="truncated" if len(raw) > 1024 else "complete"))
    return (replace(original[0], schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02), *observations,
            replace(original[-1], schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
                kernel_events_observed=9, ring_events_submitted=9, userspace_events_received=9,
                observations_written=9, argv_truncations=2))


def assess(values):
    return assess_arguments(encode_trusted_successful_exec_stream(values), root_pid=1234,
        child_pids=set(range(2000, 2008)), root_argv=("/usr/bin/python3.10", "-c", "pass"))


def test_exact_boundary_and_multiplicity_are_calibrated_from_native_records():
    vectors = child_argument_vectors()
    assert vectors[1] == ("/usr/bin/true", "")
    assert vectors[2] == ("/usr/bin/true", "argument with spaces")
    assert [sum(len(x.encode()) + 1 for x in v) for v in vectors[3:7]] == [1023, 1024, 1025, 4096]
    result = assess(records())
    assert result["complete_observations"] == 7
    assert result["truncated_observations"] == 2
    assert result["argument_bytes_qualified"] is True
    assert result["nonleader_exec_qualified"] is False
    assert result["read_failure_qualified"] is False


@pytest.mark.parametrize("index", [1, 2, 3, 4, 5, 6, 7, 8, 9])
def test_changed_argument_bytes_are_rejected_even_with_valid_stream_counts(index):
    values = list(records())
    item = values[index]
    values[index] = replace(item, argv=b"X" + item.argv[1:])
    with pytest.raises(ValueError, match="argument.*disagree"):
        assess(values)


def test_duplicate_child_pid_cannot_hide_an_omitted_exec():
    values = list(records())
    values[2] = replace(values[2], exec_pid=2001, old_pid=2001, tgid=2001)
    with pytest.raises(ValueError, match="membership"):
        assess(values)


def test_truncated_prefix_cannot_hide_a_different_total_length():
    values = list(records())
    values[7] = replace(values[7], argv_bytes_total=1026)
    with pytest.raises(ValueError, match="argument.*disagree"):
        assess(values)


def test_same_cardinality_with_wrong_vector_multiplicity_is_rejected():
    values = list(records())
    values[3] = replace(values[3], argv=values[2].argv,
        argv_bytes_total=values[2].argv_bytes_total)
    with pytest.raises(ValueError, match="argument.*disagree"):
        assess(values)


def test_v1_stream_cannot_qualify_argument_bytes():
    _, old = _sources()
    with pytest.raises(ValueError, match="v0.2"):
        assess(old)


def test_argument_probe_plan_is_frozen_into_worker_launch_and_contract():
    import hashlib
    from src.ambit.controller_capture import _canonical
    from src.ambit.controller_capture_qualification import _worker_configuration, _launch_document, qualification_contract
    from tests.ambit.test_controller_capture_qualification import configuration
    config = configuration()
    worker = _worker_configuration(config, "table-summary", {}, arguments=True)
    assert worker["argument_probe_vectors"] == [list(vector) for vector in child_argument_vectors()]
    launch = _launch_document(config, "table-summary", {}, arguments=True)
    assert launch["argv"][-1] == hashlib.sha256(_canonical(worker)).hexdigest()
    contract = qualification_contract("table-summary", 8, executable=True, arguments=True)
    assert contract["argument_probe_vectors"] == worker["argument_probe_vectors"]
    assert contract["schema_version"] == "ambit.controller-capture-engineering-contract/v0.5"
    with pytest.raises(ValueError, match="argument probes"):
        qualification_contract("table-summary", 7, executable=True, arguments=True)
