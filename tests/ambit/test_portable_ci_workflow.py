from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github/workflows/ambit-portable.yml"


def test_linux_matrix_installs_every_native_contract_test_dependency() -> None:
    source = WORKFLOW.read_text(encoding="utf-8")

    assert "Install native contract-test dependencies" in source
    assert "sudo apt-get update" in source
    assert "sudo apt-get install --no-install-recommends -y" in source
    for package in (
        "build-essential",
        "libbpf-dev",
        "libelf-dev",
        "libjson-c-dev",
        "libssl-dev",
        "pkg-config",
        "zlib1g-dev",
    ):
        assert package in source


def test_native_dependencies_are_installed_before_the_portable_suite() -> None:
    source = WORKFLOW.read_text(encoding="utf-8")

    native = source.index("Install native contract-test dependencies")
    python = source.index("Install active AMBIT package and test dependencies")
    tests = source.index("Run portable AMBIT suite")
    assert native < python < tests
