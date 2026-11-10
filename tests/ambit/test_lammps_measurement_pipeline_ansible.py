from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_measurement_pipeline_v01.yml"
RUNNER = ROOT / "deploy/ansible/run_lammps_measurement_pipeline_v01.sh"


def test_pipeline_derives_platform_identity_and_replays_every_stage() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "native-run-registry" in source and "/bindings/" in source
    assert "production_native_step_coverage_cli" in source
    assert "registered_step_selection:" in source
    assert "workflow_graph_coverage: partial" in source
    assert source.index("Account for all registered steps") < source.index("Create missing native import stage")
    assert "allocated_nodes" in source
    assert "ambit.production-native-run-binding/v0.3" in source
    assert "allocated_node_addresses" in source
    assert "allocated_node_address_selectors" in source
    assert "allocated_node_address_values" in source
    assert "address_resolver_sha256" in source
    assert "Native scheduler binding cannot satisfy dynamic authority" in source
    assert "network-address-sha256:[0-9a-f]{64}" in source
    assert source.index(
        "Require authority-capable native scheduler binding"
    ) < source.index("Create missing native import stage")
    assert "transfer-manifest.json" in source
    assert "--node-manifest" in source
    assert "df" in source and "avail" in source
    assert "lammps_native_evidence_import_cli" in source
    assert "lammps_native_stream_canonicalization_cli" in source
    assert "lammps_native_rank_process_binding_cli" in source
    assert "lammps_native_applicability_cli" in source
    assert "lammps_native_authority_source_cli" in source
    assert "lammps_native_resource_authority_cli" in source
    assert "lammps_native_execution_authority_cli" in source
    assert "production_native_authority_binding_input_package_cli" in source
    assert "dynamic_authority_binding_package_cli" in source
    assert "authority_resource_policy_package_cli" in source
    assert "ambit_lammps_pipeline_binding_inputs_id" in source
    assert "ambit_lammps_pipeline_dynamic_bindings_id" in source
    assert "ambit_lammps_pipeline_resource_policy_resolution_id" in source
    assert (
        "ambit_lammps_pipeline_qualification_id }}-native-authority-binding-inputs"
        not in source
    )
    assert "native-identity-evidence.json" in source
    assert "trusted-binding-inputs.json" in source
    assert "authority-binding-plan.json" in source
    assert "authority-resource-policy.json" in source
    assert "Replay sealed controller qualification manifest" in source
    assert "dynamic_authority_binding_profile_cli" in source
    assert "dynamic-authority-binding-profile-qualified" in source
    assert "scheduler-operations" in source
    assert "task-utility.json" in source
    assert source.count("Independently replay") >= 10
    assert "pass-output-validated" in source
    assert "native-resource-and-invocation-applicability-qualified" in source
    assert "resource-policy-resolved-federation-pending" in source
    assert "federation-and-evaluation-pending" in source
    assert "default('pass')" not in source
    assert "--nodelist" not in source


def test_pipeline_runner_supports_explicit_resume_and_retains_one_log() -> None:
    source = RUNNER.read_text(encoding="utf-8")

    assert "AMBIT_LAMMPS_PIPELINE_RESUME" in source
    assert "run_lammps_deterministic_controller_qualification_v01.sh" in source
    assert "lammps_measurement_pipeline_v01.yml" in source
    assert "lammps-native-authority-source" in source
    assert "lammps-native-applicability" in source
    assert "lammps-native-resource-authority" in source
    assert "lammps-native-execution-authority" in source
    assert "pipeline.log" in source
    assert "AMBIT_ANSIBLE_LIMIT=white-lion-login" in source
