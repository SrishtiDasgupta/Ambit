"""Compile the archived callback and test that capture continues after a rejected sample."""
from pathlib import Path
import runpy
import tempfile

case = runpy.run_path("tests/ambit/test_network_transfer_socket_identity.py")
original_compile = case["compile_and_run"]


def exercise_continuation(directory, source):
    harness, marker, _ = source.partition("int main(void) {")
    assert marker
    original_compile(directory, harness + """
int main(void) {
    struct output_state output = {.descriptor = 1};
    struct test_record good = {1}, bad = {0};
    assert(receive_record(&output, &good, sizeof(good)) == 0);
    assert(receive_record(&output, &bad, sizeof(bad)) == 0);
    assert(receive_record(&output, &good, sizeof(good)) == 0);
    assert(output.records_received == 3 && output.records_written == 2);
    assert(output.abi_records_rejected == 1 && output.write_failures == 0);
    return 0;
}
""")


test = case["test_callback_counts_rejected_receive_even_when_poll_fails"]
test.__globals__["compile_and_run"] = exercise_continuation
with tempfile.TemporaryDirectory() as work:
    test(Path(work))
print("three callbacks, two records written, one counted rejection, zero write failures")
