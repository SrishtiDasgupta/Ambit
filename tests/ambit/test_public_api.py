from __future__ import annotations

import src.ambit as ambit
import src.ambit.schemas as schemas


RUNTIME_RELATIONSHIP_EXPORTS = (
    "RuntimeEntityReference",
    "RuntimeEntityType",
    "RuntimeRelationship",
    "RuntimeRelationshipRecord",
    "RuntimeRelationshipRecordValidationError",
)


RUN_ARTIFACT_EXPORTS = ("EvidenceSourceRole",)

EVIDENCE_RESOLUTION_EXPORTS = (
    "EvidenceResolutionError",
    "ResolvedEvidenceReference",
    "ResolvedRecordEvidence",
    "resolve_record_evidence",
)

GRAPH_BUILD_REPORT_EXPORTS = (
    "GraphBuildReport",
    "GraphBuildReportValidationError",
    "GraphRecordDisposition",
    "GraphRecordDispositionEntry",
    "validate_graph_build_accounting",
    "validate_graph_build_outputs",
)

GRAPH_EVIDENCE_POLICY_EXPORTS = (
    "PILOT_GRAPH_EVIDENCE_POLICY_V01",
    "GraphEvidenceAssessment",
    "GraphEvidenceDecision",
    "GraphEvidencePolicyError",
    "assess_runtime_relationship",
)

RUNTIME_PROJECTION_EXPORTS = (
    "RuntimeRelationshipProjection",
    "RuntimeRelationshipProjectionError",
    "project_runtime_relationships",
)

RUNTIME_GRAPH_BUILD_EXPORTS = (
    "RuntimeGraphBuildResult",
    "build_runtime_job_graph",
)

PROCESS_SENSOR_EXPORTS = (
    "PROCESS_SENSOR_SCHEMA_V01",
    "ExecEvent",
    "ExitEvent",
    "ForkEvent",
    "ProcessEventCommon",
    "ProcessEventKind",
    "ProcessLifecycleEvent",
    "ProcessSensorContext",
    "ProcessSensorHealth",
    "ProcessSensorRecordValidationError",
    "ProcessSensorScopeMatch",
    "ProcessSensorScopeType",
    "ProcessSensorStatus",
)

PROCESS_SENSOR_CALIBRATION_EXPORTS = (
    "PROCESS_SENSOR_CALIBRATION_CELL_SCHEMA_V01",
    "PROCESS_SENSOR_CALIBRATION_PROVENANCE_SCHEMA_V01",
    "PROCESS_SENSOR_CALIBRATION_RESULT_SCHEMA_V01",
    "CalibrationProvenance",
    "CalibrationFailure",
    "CalibrationStage",
    "CalibrationTraceDisposition",
    "PeakEventCounts",
    "ProcessEventCounts",
    "ProcessSensorCalibrationCell",
    "ProcessSensorCalibrationResult",
    "ProcessSensorCalibrationValidationError",
    "ProcessStressWorkload",
    "StressWorkloadProfile",
)

PROCESS_SENSOR_CALIBRATION_SERVICE_EXPORTS = (
    "validate_process_sensor_calibration",
)

PROCESS_SENSOR_CALIBRATION_CAMPAIGN_EXPORTS = (
    "PROCESS_SENSOR_CALIBRATION_CAMPAIGN_PLAN_SCHEMA_V01",
    "PROCESS_SENSOR_CALIBRATION_CAMPAIGN_OUTCOME_SCHEMA_V01",
    "CalibrationCampaignEntry",
    "CalibrationCampaignRunIndexEntry",
    "CalibrationCampaignTermination",
    "ProcessSensorCalibrationCampaignPlan",
    "ProcessSensorCalibrationCampaignOutcome",
    "ProcessSensorCalibrationCampaignValidationError",
)

PROCESS_SENSOR_CALIBRATION_CAMPAIGN_SERVICE_EXPORTS = (
    "build_functional_candidate_campaign",
    "build_screening_sentinel_campaign",
    "CalibrationCampaignExecutionError",
    "CalibrationCampaignRunPlanBuilder",
    "CalibrationCampaignRunPlanConfiguration",
    "CalibrationCampaignRunPlanConfigurationError",
    "execute_calibration_campaign",
    "make_calibration_campaign_run_plan_builder",
    "validate_calibration_campaign_artifacts",
)

PROCESS_SENSOR_CALIBRATION_SCREENING_EXPORTS = (
    "PROCESS_SENSOR_CALIBRATION_SCREENING_OUTCOME_SCHEMA_V01",
    "CalibrationScreeningTermination",
    "ProcessSensorCalibrationScreeningOutcome",
    "ProcessSensorCalibrationScreeningValidationError",
)

PROCESS_SENSOR_CALIBRATION_SCREENING_SERVICE_EXPORTS = (
    "CalibrationScreeningExecutionError",
    "execute_calibration_screening_campaign",
    "validate_calibration_screening_artifacts",
)

CAMPAIGN_ANALYSIS_EXPORTS = (
    "CampaignAnalysisError",
    "ResolvedCampaignArtifacts",
    "ResolvedCampaignRunArtifacts",
    "resolve_campaign_run_artifacts",
)

PROCESS_SENSOR_SCREENING_ANALYSIS_EXPORTS = (
    "PROCESS_SENSOR_SCREENING_ANALYSIS_SCHEMA_V01",
    "ProcessSensorScreeningAnalysisError",
    "ProcessSensorScreeningAnalysisReport",
    "ProcessSensorScreeningGroup",
    "ProcessSensorScreeningRunRow",
    "analyze_process_screening_campaign",
    "read_process_screening_analysis",
    "write_process_screening_analysis",
)

PROCESS_SENSOR_BOUNDARY_EXPORTS = (
    "PROCESS_SENSOR_BOUNDARY_SELECTION_POLICY_V01",
    "PROCESS_SENSOR_BOUNDARY_SELECTION_SCHEMA_V01",
    "PROCESS_SENSOR_BOUNDARY_OUTCOME_SCHEMA_V01",
    "CalibrationBoundaryTermination",
    "ProcessSensorBoundarySelection",
    "ProcessSensorBoundarySelectionValidationError",
    "ProcessSensorBoundaryOutcomeValidationError",
    "ProcessSensorCalibrationBoundaryOutcome",
)

PROCESS_SENSOR_BOUNDARY_SERVICE_EXPORTS = (
    "CalibrationBoundaryExecutionError",
    "ProcessSensorBoundaryCampaignDesign",
    "ProcessSensorBoundaryCampaignError",
    "build_process_sensor_boundary_campaign",
    "execute_calibration_boundary_campaign",
    "validate_calibration_boundary_artifacts",
)

SLURM_SNAPSHOT_EXPORTS = (
    "SLURM_SNAPSHOT_SCHEMA_V01",
    "SlurmCommandStatus",
    "SlurmPayloadDisposition",
    "SlurmSnapshotKind",
    "SlurmSnapshotRequest",
    "SlurmSnapshotResult",
    "SlurmSnapshotValidationError",
)

SLURM_SNAPSHOT_SERVICE_EXPORTS = (
    "SlurmCommandResult",
    "SlurmCommandTimedOut",
    "SlurmSnapshotCollectorConfiguration",
    "collect_slurm_snapshot",
)

SLURM_NORMALIZED_SNAPSHOT_EXPORTS = (
    "SLURM_NORMALIZED_SNAPSHOT_SCHEMA_V01",
    "SlurmExitObservation",
    "SlurmJobIdentity",
    "SlurmJobLocator",
    "SlurmJobObservation",
    "SlurmNormalizedSnapshot",
    "SlurmNormalizedSnapshotValidationError",
    "SlurmReportedProcessLocator",
    "SlurmSourceMessage",
    "SlurmStepKind",
    "SlurmStepObservation",
)

SLURM_NORMALIZER_SERVICE_EXPORTS = (
    "SUPPORTED_DATA_PARSER",
    "SUPPORTED_SLURM_RELEASE",
    "SlurmNormalizationError",
    "SlurmNormalizationFailure",
    "normalize_slurm_snapshot",
)

SLURM_NORMALIZATION_REPORT_EXPORTS = (
    "SLURM_NORMALIZATION_REPORT_SCHEMA_V01",
    "SlurmNormalizationDisposition",
    "SlurmNormalizationReport",
    "SlurmNormalizationReportValidationError",
)

SLURM_NORMALIZATION_RUN_EXPORTS = (
    "SLURM_NORMALIZER_IDENTIFIER",
    "SLURM_NORMALIZER_VERSION",
    "run_slurm_snapshot_normalization",
)

SLURM_RECONCILIATION_EXPORTS = (
    "SLURM_RECONCILIATION_SCHEMA_V01",
    "SlurmFinalJobEmptyEvidence",
    "SlurmFinalJobEvidenceKind",
    "SlurmFinalJobUnusableEvidence",
    "SlurmReconciliationDisposition",
    "SlurmReconciliationIssueCode",
    "SlurmReconciliationResult",
    "SlurmReconciliationValidationError",
)

SLURM_RECONCILIATION_SERVICE_EXPORTS = (
    "reconcile_slurm_snapshots",
)

SLURM_RECONCILIATION_ARTIFACT_EXPORTS = (
    "SlurmReconciliationArtifactReference",
    "SlurmReconciliationArtifacts",
)

SLURM_RECONCILIATION_ARTIFACT_SERVICE_EXPORTS = (
    "SlurmReconciliationArtifactError",
    "SlurmReconciliationArtifactFailure",
    "load_slurm_reconciliation_artifacts",
    "reconcile_slurm_artifacts",
)

SLURM_RECONCILIATION_RUN_EXPORTS = (
    "SLURM_RECONCILIATION_RUN_REPORT_SCHEMA_V01",
    "SLURM_RECONCILER_IDENTIFIER",
    "SLURM_RECONCILER_VERSION",
    "SlurmReconciliationRunReport",
    "run_slurm_reconciliation",
)

PILOT_CSV_SUMMARY_EXPORTS = (
    "PILOT_CSV_SUMMARY_EXPECTED_OUTPUT",
    "PILOT_CSV_SUMMARY_EXPECTED_OUTPUT_SHA256",
    "PILOT_CSV_SUMMARY_INPUT",
    "PILOT_CSV_SUMMARY_INPUT_SHA256",
    "PilotCsvSummaryValidationDisposition",
    "PilotCsvSummaryValidationResult",
    "validate_pilot_csv_summary",
)

DEVICE_ACCELERATOR_SCHEMA_EXPORTS = (
    "DEVICE_ACCELERATOR_SNAPSHOT_SCHEMA_V02",
    "DeviceAcceleratorApplicability",
    "DeviceAcceleratorSnapshot",
    "DeviceAcceleratorValidationError",
    "VisibleAcceleratorDevice",
    "VisibleAcceleratorInterface",
)

DEVICE_ACCELERATOR_SERVICE_EXPORTS = (
    "DEVICE_ACCELERATOR_CANDIDATES_SCHEMA_V01",
    "DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V01",
    "DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V02",
    "DEVICE_ACCELERATOR_EVIDENCE_ARTIFACT_IDS_V01",
    "DEVICE_ACCELERATOR_PRODUCER_V01",
    "DEVICE_ACCELERATOR_SCOPE_V01",
    "DeviceAcceleratorApplicabilityError",
    "AcceleratorCandidateDisposition",
    "AcceleratorDeviceCandidate",
    "DeviceAcceleratorCaptureResult",
    "DeviceAcceleratorCaptureRunError",
    "DeviceAcceleratorLinuxError",
    "DeviceCommandResult",
    "build_device_accelerator_channel_outcome",
    "classify_accelerator_candidate",
    "derive_visible_accelerator_devices",
    "derive_device_accelerator_snapshot",
    "device_accelerator_channel_plan",
    "materialize_device_accelerator_capture",
    "observe_accelerator_device_candidates",
    "observe_current_slurm_job_cgroup_path",
    "observe_visible_accelerator_devices",
    "verify_device_accelerator_capture",
    "DEVICE_ACCELERATOR_QUALIFICATION_RESULT_SCHEMA_V01",
    "DeviceAcceleratorQualificationError",
    "DeviceAcceleratorQualificationPackage",
    "DeviceAcceleratorQualificationProfile",
    "DeviceAcceleratorQualificationResult",
    "materialize_device_accelerator_qualification",
    "verify_device_accelerator_qualification",
    "DEVICE_ACCELERATOR_CONFIGURATION_SCHEMA_V01",
    "DEVICE_ACCELERATOR_IMPLEMENTATION_SCHEMA_V01",
    "DEVICE_ACCELERATOR_PRESERVATION_KIND_V01",
    "DEVICE_ACCELERATOR_QUALIFICATION_SOURCE_SCHEMA_V01",
    "DEVICE_ACCELERATOR_VALIDATOR_SCHEMA_V01",
    "DEVICE_ACCELERATOR_VALIDATOR_V01",
    "DeviceAcceleratorBindingResult",
    "DeviceAcceleratorImplementationSources",
    "DeviceAcceleratorQualificationBindingError",
    "DeviceAcceleratorValidatorSources",
    "device_accelerator_channel_configuration_v01",
    "materialize_device_accelerator_qualification_binding",
    "DeviceAcceleratorBundleAdapterError",
    "QualifiedDeviceAcceleratorChannel",
    "load_qualified_device_accelerator_channel",
)

WORKFLOW_STATE_SCHEMA_EXPORTS = (
    "STATE_CHANGE_SCHEMA_V02",
    "TaskResultState",
    "WORKFLOW_STATE_RECONSTRUCTION_VERSION_V01",
    "WORKFLOW_STATE_TIMELINE_SCHEMA_V01",
    "WorkflowStageV02",
    "WorkflowStateEvidenceDisposition",
    "WorkflowStateInterval",
    "WorkflowStateResolution",
    "WorkflowStateResolutionDisposition",
    "WorkflowStateTimeline",
    "WorkflowStateValidationError",
)

WORKFLOW_STATE_SERVICE_EXPORTS = (
    "PRODUCTION_WORKFLOW_STATE_SOURCE_SCHEMA_V01",
    "WORKFLOW_STATE_PACKAGE_PROVENANCE_SCHEMA_V01",
    "ProductionWorkflowStateRecorder",
    "ProductionWorkflowStateSource",
    "ProductionWorkflowStateSourceConfiguration",
    "ProductionWorkflowStateSourceError",
    "WorkflowStateDecodeError",
    "WorkflowStatePackage",
    "WorkflowStatePackageError",
    "WorkflowStateReconstructionError",
    "begin_production_workflow_state_source",
    "decode_workflow_state_timeline",
    "encode_workflow_state_timeline",
    "materialize_workflow_state_package",
    "reconstruct_workflow_state",
    "resolve_workflow_state",
    "verify_workflow_state_package",
    "verify_production_workflow_state_source",
)

TASK_AUTHORITY_SCHEMA_EXPORTS = (
    "AUTHORITY_OPERATION_BINDING_SCHEMA_V01",
    "AUTHORITY_OPERATION_BINDING_SUPPORT_SCHEMA_V01",
    "TASK_AUTHORITY_CONTRACT_SCHEMA_V01",
    "TASK_AUTHORITY_EVALUATOR_VERSION_V01",
    "TASK_AUTHORITY_REPORT_SCHEMA_V01",
    "AuthorityBinding",
    "AuthorityBindings",
    "AuthorityClassification",
    "AuthorityClassificationRecord",
    "AuthorityGrant",
    "AuthorityObservation",
    "AuthorityOperationBinding",
    "AuthorityOperationBindingError",
    "AuthorityOperationBindingSet",
    "AuthorityOperationBindingStatus",
    "AuthorityOperationBindingSupport",
    "AuthorityOperationBindingSupportError",
    "AuthorityOperationBindingSupportSet",
    "AuthorityRule",
    "AuthoritySelector",
    "TaskAuthorityContract",
    "TaskAuthorityReport",
    "TaskAuthorityValidationError",
)

TASK_AUTHORITY_SERVICE_EXPORTS = (
    "AUTHORITY_OPERATION_BINDING_PACKAGE_PROVENANCE_SCHEMA_V01",
    "AUTHORITY_OBSERVATION_ASSEMBLY_PROVENANCE_SCHEMA_V01",
    "AUTHORITY_OBSERVATION_PROJECTION_PROVENANCE_SCHEMA_V01",
    "AuthorityObservationAssemblyPackage",
    "AuthorityObservationAssemblyPackageError",
    "AuthorityObservationProjectionError",
    "AuthorityObservationProjectionPackage",
    "AuthorityObservationProjectionPackageError",
    "AuthorityOperationBindingProjectionError",
    "AuthorityOperationBindingPackage",
    "AuthorityOperationBindingPackageError",
    "TASK_AUTHORITY_PACKAGE_PROVENANCE_SCHEMA_V01",
    "TASK_AUTHORITY_PACKAGE_PROVENANCE_SCHEMA_V02",
    "TASK_AUTHORITY_PACKAGE_PROVENANCE_SCHEMA_V03",
    "TaskAuthorityPackage",
    "TaskAuthorityPackageError",
    "TaskAuthorityEvaluationError",
    "decode_authority_bindings",
    "decode_authority_operation_binding_set",
    "decode_authority_operation_binding_support_set",
    "decode_authority_observations",
    "decode_task_authority_contract",
    "decode_task_authority_report",
    "encode_authority_bindings",
    "encode_authority_operation_binding_set",
    "encode_authority_operation_binding_support_set",
    "encode_authority_observations",
    "encode_task_authority_contract",
    "encode_task_authority_report",
    "evaluate_task_authority",
    "evaluate_task_authority_timeline",
    "bind_authority_operations",
    "materialize_authority_operation_binding_package",
    "materialize_task_authority_package",
    "materialize_authority_observation_assembly",
    "materialize_authority_observation_projection",
    "project_filesystem_authority_observations",
    "project_canonical_authority_observations",
    "project_canonical_authority_observations_for_task_vertices",
    "project_network_authority_observations",
    "verify_task_authority_package",
    "verify_authority_observation_assembly",
    "verify_authority_observation_projection",
    "verify_authority_operation_binding_package",
)

AUTHORITY_MEASUREMENT_SCHEMA_EXPORTS = (
    "AUTHORITY_REACHABILITY_SCHEMA_V01",
    "TASK_AUTHORITY_MEASUREMENT_SCHEMA_V01",
    "TASK_AUTHORITY_MEASUREMENT_SCHEMA_V02",
    "TASK_UTILITY_MEASUREMENT_SCHEMA_V01",
    "AuthorityMeasurementValidationError",
    "AuthorityReachabilityAssessment",
    "AuthorityReachabilityCoverage",
    "AuthorityReachabilityRecord",
    "AuthorityUnit",
    "TaskAuthorityMeasurement",
    "TaskUtilityMeasurement",
    "UtilityCost",
    "authority_unit_key",
)

AUTHORITY_MEASUREMENT_SERVICE_EXPORTS = (
    "AUTHORITY_MEASUREMENT_PACKAGE_PROVENANCE_SCHEMA_V01",
    "AuthorityMeasurementError",
    "AuthorityMeasurementPackage",
    "AuthorityMeasurementPackageError",
    "decode_authority_reachability_assessment",
    "decode_task_authority_measurement",
    "decode_task_utility_measurement",
    "encode_authority_reachability_assessment",
    "encode_task_authority_measurement",
    "encode_task_utility_measurement",
    "measure_task_authority",
    "materialize_authority_measurement_package",
    "verify_authority_measurement_package",
)

CONTROLLER_SCHEDULER_RECOVERY_SCHEMA_EXPORTS = (
    "CONTROLLER_SCHEDULER_OPERATION_RECOVERY_SCHEMA_V01",
    "ControllerSchedulerOperationRecovery",
    "ControllerSchedulerOperationRecoveryDisposition",
    "ControllerSchedulerOperationRecoveryError",
    "ControllerSchedulerOperationRecoveryPhase",
)

CONTROLLER_SCHEDULER_RECOVERY_SERVICE_EXPORTS = (
    "CONTROLLER_SCHEDULER_OPERATION_RECOVERY_PROVENANCE_SCHEMA_V01",
    "ControllerSchedulerOperationRecoveryResult",
    "decode_controller_scheduler_operation_recovery",
    "encode_controller_scheduler_operation_recovery",
    "recover_controller_scheduler_operation",
    "verify_controller_scheduler_operation_recovery",
)

CONTROLLER_SCHEDULER_BINDING_SCHEMA_EXPORTS = (
    "CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V01",
    "CONTROLLER_SCHEDULER_OPERATION_BINDING_SCHEMA_V02",
    "ControllerSchedulerOperationBinding",
    "ControllerSchedulerOperationBindingError",
    "ControllerSchedulerOperationBindingStatus",
)

CONTROLLER_SCHEDULER_BINDING_SERVICE_EXPORTS = (
    "CONTROLLER_SCHEDULER_OPERATION_BINDER_ID",
    "CONTROLLER_SCHEDULER_OPERATION_BINDER_VERSION",
    "ControllerSchedulerOperationBindingResult",
    "decode_controller_scheduler_operation_binding",
    "encode_controller_scheduler_operation_binding",
    "bind_controller_scheduler_operation",
    "derive_controller_scheduler_authority_bindings",
    "CONTROLLER_SCHEDULER_OPERATION_BINDING_PACKAGE_PROVENANCE_SCHEMA_V01",
    "ControllerSchedulerOperationBindingPackage",
    "ControllerSchedulerOperationBindingPackageError",
    "materialize_controller_scheduler_operation_binding_package",
    "verify_controller_scheduler_operation_binding_package",
)

EXPERIMENT_READINESS_EXPORTS = (
    "EXPERIMENT_READINESS_DECISION_SCHEMA_V01",
    "EXPERIMENT_READINESS_INPUT_SCHEMA_V01",
    "ExperimentReadinessArtifact",
    "ExperimentReadinessAssessment",
    "ExperimentReadinessDecision",
    "ExperimentReadinessDisposition",
    "ExperimentReadinessGate",
    "ExperimentReadinessGateDisposition",
    "ExperimentReadinessInput",
    "ExperimentReadinessValidationError",
    "decode_experiment_readiness_decision",
    "decode_experiment_readiness_input",
    "encode_experiment_readiness_decision",
    "encode_experiment_readiness_input",
    "evaluate_experiment_readiness",
    "EXPERIMENT_READINESS_PACKAGE_PROVENANCE_SCHEMA_V01",
    "ExperimentReadinessArtifactSource",
    "ExperimentReadinessPackage",
    "ExperimentReadinessPackageError",
    "materialize_experiment_readiness_package",
    "verify_experiment_readiness_package",
)

PRODUCTION_SENSOR_BUNDLE_ADMISSION_EXPORTS = (
    "AdmittedProductionChannel",
    "AdmittedProductionSensorBundle",
    "ProductionChannelBindingRoots",
    "ProductionSensorBundleAdmissionError",
    "assemble_production_sensor_bundle",
    "load_qualified_production_sensor_bundle",
    "ProductionCompatibilityContext",
    "ProductionCompatibilityPackage",
    "ProductionCompatibilityPackageError",
    "materialize_production_compatibility_package",
    "verify_production_compatibility_package",
)


def test_runtime_relationship_types_are_part_of_schema_public_api() -> None:
    for name in RUNTIME_RELATIONSHIP_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None


def test_runtime_relationship_types_are_part_of_ambit_public_api() -> None:
    for name in RUNTIME_RELATIONSHIP_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_evidence_source_role_is_part_of_both_public_apis() -> None:
    for name in RUN_ARTIFACT_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_evidence_resolution_is_part_of_ambit_public_api() -> None:
    for name in EVIDENCE_RESOLUTION_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_graph_build_report_is_part_of_both_public_apis() -> None:
    for name in GRAPH_BUILD_REPORT_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_graph_evidence_policy_is_part_of_ambit_public_api() -> None:
    for name in GRAPH_EVIDENCE_POLICY_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_runtime_projection_is_part_of_ambit_public_api() -> None:
    for name in RUNTIME_PROJECTION_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_runtime_graph_build_is_part_of_ambit_public_api() -> None:
    for name in RUNTIME_GRAPH_BUILD_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_process_sensor_types_are_part_of_both_public_apis() -> None:
    for name in PROCESS_SENSOR_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_process_sensor_calibration_types_are_part_of_both_public_apis() -> None:
    for name in PROCESS_SENSOR_CALIBRATION_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_process_sensor_calibration_validator_is_part_of_ambit_public_api() -> None:
    for name in PROCESS_SENSOR_CALIBRATION_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_process_sensor_campaign_types_are_part_of_both_public_apis() -> None:
    for name in PROCESS_SENSOR_CALIBRATION_CAMPAIGN_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_process_sensor_campaign_builder_is_part_of_ambit_public_api() -> None:
    for name in PROCESS_SENSOR_CALIBRATION_CAMPAIGN_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_process_sensor_screening_types_are_part_of_both_public_apis() -> None:
    for name in PROCESS_SENSOR_CALIBRATION_SCREENING_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_process_sensor_screening_services_are_part_of_ambit_public_api() -> None:
    for name in PROCESS_SENSOR_CALIBRATION_SCREENING_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_campaign_analysis_is_part_of_ambit_public_api() -> None:
    for name in CAMPAIGN_ANALYSIS_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_process_sensor_screening_analysis_is_part_of_ambit_public_api() -> None:
    for name in PROCESS_SENSOR_SCREENING_ANALYSIS_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_process_sensor_boundary_types_are_part_of_both_public_apis() -> None:
    for name in PROCESS_SENSOR_BOUNDARY_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_process_sensor_boundary_services_are_part_of_ambit_public_api() -> None:
    for name in PROCESS_SENSOR_BOUNDARY_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_slurm_snapshot_types_are_part_of_both_public_apis() -> None:
    for name in SLURM_SNAPSHOT_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_slurm_snapshot_collector_is_part_of_ambit_public_api() -> None:
    for name in SLURM_SNAPSHOT_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_normalized_slurm_types_are_part_of_both_public_apis() -> None:
    for name in SLURM_NORMALIZED_SNAPSHOT_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_slurm_normalizer_is_part_of_ambit_public_api() -> None:
    for name in SLURM_NORMALIZER_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_slurm_normalization_report_is_part_of_both_public_apis() -> None:
    for name in SLURM_NORMALIZATION_REPORT_EXPORTS:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_slurm_normalization_run_is_part_of_ambit_public_api() -> None:
    for name in SLURM_NORMALIZATION_RUN_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_slurm_reconciliation_is_part_of_both_public_apis() -> None:
    for name in SLURM_RECONCILIATION_EXPORTS:
        assert name in schemas.__all__
        assert name in ambit.__all__
        assert getattr(schemas, name) is not None
        assert getattr(ambit, name) is not None
    for name in SLURM_RECONCILIATION_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_slurm_reconciliation_artifacts_are_part_of_public_apis() -> None:
    for name in SLURM_RECONCILIATION_ARTIFACT_EXPORTS:
        assert name in schemas.__all__
        assert name in ambit.__all__
        assert getattr(schemas, name) is not None
        assert getattr(ambit, name) is not None
    for name in SLURM_RECONCILIATION_ARTIFACT_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_slurm_reconciliation_run_is_part_of_ambit_public_api() -> None:
    for name in SLURM_RECONCILIATION_RUN_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_pilot_csv_summary_contract_is_part_of_ambit_public_api() -> None:
    for name in PILOT_CSV_SUMMARY_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_device_accelerator_schema_is_part_of_both_public_apis() -> None:
    for name in DEVICE_ACCELERATOR_SCHEMA_EXPORTS:
        assert name in schemas.__all__
        assert name in ambit.__all__
        assert getattr(schemas, name) is not None
        assert getattr(ambit, name) is not None


def test_device_accelerator_services_are_part_of_ambit_public_api() -> None:
    for name in DEVICE_ACCELERATOR_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_workflow_state_schema_is_part_of_both_public_apis() -> None:
    for name in WORKFLOW_STATE_SCHEMA_EXPORTS:
        assert name in schemas.__all__
        assert name in ambit.__all__
        assert getattr(schemas, name) is not None
        assert getattr(ambit, name) is not None


def test_workflow_state_services_are_part_of_ambit_public_api() -> None:
    for name in WORKFLOW_STATE_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_task_authority_schema_is_part_of_both_public_apis() -> None:
    for name in TASK_AUTHORITY_SCHEMA_EXPORTS:
        assert name in schemas.__all__
        assert name in ambit.__all__
        assert getattr(schemas, name) is not None
        assert getattr(ambit, name) is not None


def test_task_authority_services_are_part_of_ambit_public_api() -> None:
    for name in TASK_AUTHORITY_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_authority_measurement_is_part_of_the_public_api() -> None:
    for name in AUTHORITY_MEASUREMENT_SCHEMA_EXPORTS:
        assert name in schemas.__all__
        assert name in ambit.__all__
        assert getattr(schemas, name) is not None
        assert getattr(ambit, name) is not None
    for name in AUTHORITY_MEASUREMENT_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_controller_scheduler_recovery_is_part_of_the_public_api() -> None:
    for name in CONTROLLER_SCHEDULER_RECOVERY_SCHEMA_EXPORTS:
        assert name in schemas.__all__
        assert name in ambit.__all__
        assert getattr(schemas, name) is not None
        assert getattr(ambit, name) is not None


def test_controller_scheduler_binding_is_part_of_the_public_api() -> None:
    for name in CONTROLLER_SCHEDULER_BINDING_SCHEMA_EXPORTS:
        assert name in schemas.__all__
        assert name in ambit.__all__
        assert getattr(schemas, name) is not None
        assert getattr(ambit, name) is not None
    for name in CONTROLLER_SCHEDULER_BINDING_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None
    for name in CONTROLLER_SCHEDULER_RECOVERY_SERVICE_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None


def test_experiment_readiness_is_part_of_the_public_api() -> None:
    for name in EXPERIMENT_READINESS_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None
    for name in EXPERIMENT_READINESS_EXPORTS[:10]:
        assert name in schemas.__all__
        assert getattr(schemas, name) is not None


def test_production_sensor_bundle_admission_is_part_of_ambit_public_api() -> None:
    for name in PRODUCTION_SENSOR_BUNDLE_ADMISSION_EXPORTS:
        assert name in ambit.__all__
        assert getattr(ambit, name) is not None
