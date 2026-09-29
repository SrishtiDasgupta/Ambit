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
    "decode_canonical_record_line",
    "encode_canonical_record",
    "encode_job_graph",
    "read_evidence_manifest",
    "read_graph_build_report",
    "read_job_graph",
    "read_run_outcome",
    "read_run_plan",
    "read_canonical_record_stream",
    "sha256_file",
    "write_evidence_manifest",
    "write_graph_build_report",
    "write_job_graph",
    "write_run_outcome",
    "write_run_plan",
    "write_canonical_record_stream",
]
