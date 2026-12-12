"""Run the historical test with the missing native record fields supplied in memory."""
import runpy
from unittest.mock import patch

from src.ambit.isc_e1_native import binding_for


def complete_fixture(scheduler, candidates):
    [(ctx, event, output)] = candidates
    ctx.producer_instance_id = event.producer_instance_id = output.producer_instance_id = "fixture-producer"
    event.filename = b"/usr/bin/sbatch"
    event.filename_truncated = False
    output.tgid, output.exec_boot_ns = event.tgid, event.boot_ns
    output.prefix = b"Submitted batch job 11\n"
    output.bytes_written = len(output.prefix)
    result = binding_for(scheduler, candidates)
    print(result["verdict"], result["disagreements"])
    return result


case = runpy.run_path("tests/ambit/test_isc_f21_dependency.py")
with patch("src.ambit.isc_e1_native.binding_for", complete_fixture):
    case["test_direct_submission_without_dependency_ignores_scheduler_dependency"]()
