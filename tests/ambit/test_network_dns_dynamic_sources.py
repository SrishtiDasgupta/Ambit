from __future__ import annotations

import shutil
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/ambit/sensors/network"


def test_tracing_hooks_compile_with_implicit_context_under_strict_warnings(tmp_path):
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("C compiler is unavailable")
    source = (SOURCE / "network_dns_dynamic_v02.bpf.c").read_text()
    hooks = re.findall(r"int BPF_PROG\([^\n]+\)\n\{.*?\n\}", source, re.S)
    assert len(hooks) == 6
    # Model the implicit parameter supplied to the implementation by libbpf.
    unit = tmp_path / "hooks.c"
    unit.write_text(
        '#include <stddef.h>\nstruct socket; struct msghdr;\n'
        '#define BPF_PROG(name, ...) name(unsigned long long *ctx, __VA_ARGS__)\n'
        'int send_enter(struct socket *, struct msghdr *, int);\n'
        'int send_exit(int, int);\n' + '\n'.join(hooks) + '\n'
    )
    result = subprocess.run(
        [compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
         "-fsyntax-only", str(unit)], capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


def test_dynamic_abi_c_layout_matches_independent_decoder(tmp_path):
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("C compiler is unavailable")
    source = tmp_path / "abi.c"
    source.write_text('#include <stddef.h>\n#include "network_dns_dynamic_abi_v02.h"\n'
        '_Static_assert(sizeof(struct ambit_dns2_record) == 1184, "size");\n'
        '_Static_assert(offsetof(struct ambit_dns2_record, query_payload) == 160, "query offset");\n'
        '_Static_assert(offsetof(struct ambit_dns2_record, response_payload) == 672, "response offset");\n'
        'int main(void) {return 0;}\n')
    result = subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic", "-fsyntax-only",
        "-I", str(SOURCE), str(source)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_dynamic_producer_has_no_configured_subject_and_covers_batch_bypass():
    abi = (SOURCE / "network_dns_dynamic_abi_v02.h").read_text()
    source = (SOURCE / "network_dns_dynamic_v02.bpf.c").read_text()
    config = abi.split("struct ambit_dns2_config {", 1)[1].split("};", 1)[0]
    assert all(name not in config for name in ("pid", "tgid", "uid", "comm"))
    for hook in ("sock_sendmsg", "inet_sendmsg", "inet6_sendmsg"):
        assert f'SEC("fentry/{hook}")' in source and f'SEC("fexit/{hook}")' in source
    assert "bpf_get_current_pid_tgid" in source and "bpf_get_socket_cookie" in source
    assert "bpf_current_task_under_cgroup" in source and "start_boottime" in source
    assert "sender_payload_mismatches" in source and "BPF_NOEXIST" in source


def test_preparation_is_new_immutable_reproducible_epoch():
    source = (ROOT / "scripts/prepare_network_dns_dynamic_v02.sh").read_text()
    assert "for build_pass in first second" in source
    assert "-Wall -Wextra -Werror -pedantic" in source
    assert '[ -s "$vmlinux_header" ]' in source and '[ ! -L "$vmlinux_header" ]' in source
    assert 'cmp "$temporary/first.bpf.o" "$temporary/second.bpf.o"' in source
    assert "runtime-source-SHA256SUMS" in source


def test_query_copy_bounds_use_full_width_helper_arguments():
    source = (SOURCE / "network_dns_dynamic_v02.bpf.c").read_text()
    query = source.split("static __always_inline int query_bytes(", 1)[1].split(
        "static __always_inline int server(", 1)[0]
    assert "ambit_dns2_u64 copied = 0;" in query
    assert "ambit_dns2_u64 size;" in query
    assert 'asm volatile("" : "+r"(size));' in query
    assert 'asm volatile("" : "+r"(copied));' in query
    assert query.index('asm volatile("" : "+r"(copied));') < query.index(
        "copied >= AMBIT_DNS2_PAYLOAD_BYTES") < query.index("bpf_probe_read_user(")
    assert "size > AMBIT_DNS2_PAYLOAD_BYTES - copied" in query
    assert "copied + size >" not in query


@pytest.mark.parametrize("hook", ["dns2_query", "dns2_response"])
def test_packet_payload_helpers_preserve_explicit_length_bounds(hook):
    source = (SOURCE / "network_dns_dynamic_v02.bpf.c").read_text()
    body = source.split(f"int {hook}(struct __sk_buff *skb)", 1)[1].split(
        '\n}\n', 1)[0]
    assert "ambit_dns2_u64 length;" in body
    barrier = body.index('asm volatile("" : "+r"(length));')
    bounds = body.index("if (length < 12U || length > AMBIT_DNS2_PAYLOAD_BYTES")
    helper = body.index("bpf_skb_load_bytes(")
    assert barrier < bounds < helper
