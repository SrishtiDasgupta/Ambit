"""Persistence adapters for AMBIT artifacts.

Storage modules depend on domain schemas. Domain schemas never depend on storage.
"""

from .json_run_artifacts import (
    ArtifactAlreadyExistsError,
    ArtifactDecodeError,
    read_evidence_manifest,
    read_run_outcome,
    read_run_plan,
    sha256_file,
    write_evidence_manifest,
    write_run_outcome,
    write_run_plan,
)
from .jsonl_canonical_records import (
    CanonicalRecordDecodeError,
    CanonicalRecordStreamAlreadyExistsError,
    CanonicalRecordStreamValidationError,
    decode_canonical_record_line,
    encode_canonical_record,
    read_canonical_record_stream,
    write_canonical_record_stream,
)
from .json_job_graph import (
    JobGraphAlreadyExistsError,
    JobGraphDecodeError,
    encode_job_graph,
    read_job_graph,
    write_job_graph,
)
from .json_graph_build_report import (
    GraphBuildReportAlreadyExistsError,
    GraphBuildReportDecodeError,
    read_graph_build_report,
    write_graph_build_report,
)
from .jsonl_process_sensor_records import (
    ProcessSensorRecordDecodeError,
    ProcessSensorStreamAlreadyExistsError,
    ProcessSensorStreamValidationError,
    decode_process_sensor_record_line,
    encode_process_sensor_record,
    read_process_sensor_stream,
    validate_process_sensor_stream,
    write_process_sensor_stream,
)
from .json_process_sensor_calibration import (
    ProcessSensorCalibrationAlreadyExistsError,
    ProcessSensorCalibrationDecodeError,
    calibration_cell_sha256,
    read_calibration_cell,
    read_calibration_provenance,
    read_calibration_result,
    write_calibration_cell,
    write_calibration_provenance,
    write_calibration_result,
)
from .json_slurm_snapshot import (
    SlurmSnapshotDecodeError,
    read_slurm_snapshot_result,
    write_slurm_snapshot_result,
)
from .json_slurm_normalization import (
    SlurmNormalizationDecodeError,
    read_slurm_normalization_report,
    read_slurm_normalized_snapshot,
    write_slurm_normalization_report,
    write_slurm_normalized_snapshot,
)
from .json_slurm_reconciliation import (
    SlurmReconciliationDecodeError,
    read_slurm_reconciliation_result,
    read_slurm_reconciliation_run_report,
    write_slurm_reconciliation_result,
    write_slurm_reconciliation_run_report,
)
from .json_pilot_barrier import (
    PilotBarrierDecodeError,
    decode_pilot_barrier_record,
    encode_pilot_barrier_record,
)

__all__ = [
    "ArtifactAlreadyExistsError",
    "ArtifactDecodeError",
    "CanonicalRecordDecodeError",
    "CanonicalRecordStreamAlreadyExistsError",
    "CanonicalRecordStreamValidationError",
    "JobGraphAlreadyExistsError",
    "JobGraphDecodeError",
    "GraphBuildReportAlreadyExistsError",
    "GraphBuildReportDecodeError",
    "ProcessSensorRecordDecodeError",
    "ProcessSensorStreamAlreadyExistsError",
    "ProcessSensorStreamValidationError",
    "ProcessSensorCalibrationAlreadyExistsError",
    "ProcessSensorCalibrationDecodeError",
    "PilotBarrierDecodeError",
    "SlurmSnapshotDecodeError",
    "SlurmNormalizationDecodeError",
    "calibration_cell_sha256",
    "decode_canonical_record_line",
    "decode_process_sensor_record_line",
    "decode_pilot_barrier_record",
    "encode_canonical_record",
    "encode_process_sensor_record",
    "encode_pilot_barrier_record",
    "encode_job_graph",
    "read_evidence_manifest",
    "read_graph_build_report",
    "read_job_graph",
    "read_run_outcome",
    "read_run_plan",
    "read_canonical_record_stream",
    "read_process_sensor_stream",
    "read_calibration_cell",
    "read_calibration_provenance",
    "read_calibration_result",
    "read_slurm_snapshot_result",
    "read_slurm_normalization_report",
    "read_slurm_reconciliation_result",
    "read_slurm_reconciliation_run_report",
    "read_slurm_normalized_snapshot",
    "sha256_file",
    "write_evidence_manifest",
    "write_graph_build_report",
    "write_job_graph",
    "write_run_outcome",
    "write_run_plan",
    "write_canonical_record_stream",
    "validate_process_sensor_stream",
    "write_process_sensor_stream",
    "write_calibration_cell",
    "write_calibration_provenance",
    "write_calibration_result",
    "write_slurm_snapshot_result",
    "write_slurm_normalization_report",
    "write_slurm_reconciliation_result",
    "write_slurm_reconciliation_run_report",
    "SlurmReconciliationDecodeError",
    "write_slurm_normalized_snapshot",
]
