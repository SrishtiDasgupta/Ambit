from pathlib import Path
import shutil
import subprocess
import re

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "src/ambit/sensors/network"


def test_shared_socket_hooks_and_lengths_are_strict_warning_safe():
    bodies = []
    for name in ("listen_accept", "transfer", "shutdown"):
        source = (SOURCES / f"network_socket_{name}_v03.bpf.c").read_text()
        bodies.extend(re.findall(r"int BPF_PROG\(.*?\n\{(.*?)\n\}", source, re.S))
        assert "result > sizeof(endpoint->address)" not in source
    # Twelve base hooks and the two optional Unix pathname lookup hooks.
    assert len(bodies) == 14
    assert all("(void)ctx;" in body for body in bodies)
    shared = (SOURCES / "network_socket_listen_accept_v03.bpf.c").read_text()
    assert "int index;" not in shared
    # Check signedness, not an exact spelling/count: full-buffer truncation
    # correctly uses >=, while the length clamp still uses >. Executing C
    # regressions cover that boundary behavior separately.
    comparisons = re.findall(
        r"result\s*(?:>=|>)\s*(\([^()\n]+\))?\s*sizeof\(endpoint->address\)", shared)
    assert comparisons
    assert all(cast == "(long)" for cast in comparisons)


def test_subtree_matching_delegates_dynamic_membership_to_kernel_helper(tmp_path):
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("C compiler unavailable")
    source = (SOURCES / "network_socket_listen_accept_v03.bpf.c").read_text()
    matched = source.split("static __always_inline int matched(void)", 1)[1].split(
        "static __always_inline int endpoint_from_user", 1)[0]
    unit = tmp_path / "scope.c"
    unit.write_text('''#include <stdint.h>
#define AMBIT_NETOP3_SUBTREE 1
#define AMBIT_NETWORK_SOCKET_OPERATION_ABI_V03 3
typedef uint32_t ambit_netop3_u32;
typedef uint64_t ambit_netop3_u64;
struct ambit_network_socket_operation_config_v03 {
    uint32_t abi_version, scope_match; uint64_t target_cgroup_id;
};
static struct ambit_network_socket_operation_config_v03 config = {3, 2, 42};
static int ambit_netop3_lifecycle_config, ambit_net_tree;
static uint64_t current = 99;
static int member, calls;
static void *bpf_map_lookup_elem(const void *map, const void *key) {
    (void)map; (void)key; return &config;
}
static uint64_t bpf_get_current_cgroup_id(void) {return current;}
static int bpf_current_task_under_cgroup(const void *map, unsigned index) {
    if (map != &ambit_net_tree || index != 0) return -1;
    calls++; return member;
}
static int matched(void)''' + matched + '''
int main(void) {
    member = 0; if (matched() != 0) return 1;
    member = 1; if (matched() != 1) return 2;
    current = 777; if (matched() != 1) return 3;
    member = -1; if (matched() != 0) return 4;
    if (calls != 4) return 5;
    config.scope_match = 0; current = 42; if (matched() != 1) return 6;
    current = 777; if (matched() != 0) return 7;
    config.scope_match = 1; member = 1; if (matched() != 0) return 8;
    config.scope_match = 99; if (matched() != 0) return 9;
    return 0;
}
''')
    binary = tmp_path / "scope"
    compiled = subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
        "-pedantic", str(unit), "-o", str(binary)], capture_output=True, text=True)
    assert compiled.returncode == 0, compiled.stderr
    assert subprocess.run([str(binary)], check=False).returncode == 0


def test_subtree_uses_kernel_membership_instead_of_a_frozen_child_list():
    source = (SOURCES / "network_socket_listen_accept_v03.bpf.c").read_text()
    assert "BPF_MAP_TYPE_CGROUP_ARRAY" in source
    assert "config->scope_match == 2U" in source
    assert "bpf_current_task_under_cgroup(&ambit_net_tree, 0U) == 1" in source
    assert "defined(AMBIT_NETOP3_SUBTREE) && defined(AMBIT_NETOP3_SCOPE_SET)" in source


def test_subtree_collector_checks_opened_cgroup_before_readiness():
    source = (SOURCES / "network_connect_qualification_collector_v01.c").read_text()
    assert "cgroup_stat.st_ino != target_cgroup_id" in source
    assert "cgroup_fs.f_type != CGROUP2_SUPER_MAGIC" in source
    assert "config.scope_match = 2U;" in source
    assert 'map_fd(object, "ambit_net_tree")' in source
    assert "bpf_map_update_elem(tree_fd, &zero, &cgroup_fd, BPF_ANY)" in source
    assert "O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW" in source
    assert "if (cgroup_fd >= 0)" in source


def test_subtree_build_is_separate_and_reproducible():
    source = (ROOT / "scripts/prepare_network_socket_subtree_v01.sh").read_text()
    assert "for build_pass in first second" in source
    assert "-DAMBIT_NETOP3_SUBTREE=1" in source
    assert "-DAMBIT_NETWORK_SOCKET_SUBTREE_COLLECTOR=1" in source
    assert "network_socket_transfer_v03" in source and "network_socket_shutdown_v03" in source
    assert "-Wall -Wextra -Werror -pedantic" in source
    assert 'cmp "$temporary/first/$artifact" "$temporary/second/$artifact"' in source
