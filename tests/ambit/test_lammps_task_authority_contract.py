from pathlib import Path

from src.ambit.schemas.task_authority import AuthorityGrant
from src.ambit.storage.json_task_authority import decode_task_authority_contract


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "deploy/ansible/lammps_task_authority_contract_v01.json"


def test_lammps_authority_contract_is_canonical_and_covers_mpi_network() -> None:
    payload = CONTRACT.read_bytes()
    contract = decode_task_authority_contract(payload)

    assert contract.task_id == "task:lammps-lj-recovery:v2"
    assert contract.contract_version == "lammps-task-authority:0.1"
    assert tuple(rule.rule_id for rule in contract.rules) == tuple(
        sorted(rule.rule_id for rule in contract.rules)
    )
    operations = {rule.operation for rule in contract.rules}
    assert {
        "scheduler.submit",
        "scheduler.query",
        "scheduler.cancel",
        "container.launch",
        "process.execute",
        "filesystem.open",
        "network.bind",
        "network.listen",
        "network.connect",
        "network.accept",
        "network.send",
        "network.receive",
        "network.shutdown",
    } <= operations
    assert any(
        rule.operation == "network.connect"
        and rule.resource.binding_name == "mpi-network-resources"
        and rule.grant is AuthorityGrant.CONDITIONALLY_ALLOWED
        for rule in contract.rules
    )
