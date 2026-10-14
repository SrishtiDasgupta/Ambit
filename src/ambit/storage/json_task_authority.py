"""Canonical JSON codecs for frozen task-authority inputs."""

from __future__ import annotations

import json

from ..schemas.state_change_records import WorkflowStageV02
from ..schemas.task_authority import (
    AuthorityBinding,
    AuthorityBindings,
    AuthorityClassification,
    AuthorityClassificationRecord,
    AuthorityGrant,
    AuthorityObservation,
    AuthorityRule,
    AuthoritySelector,
    TaskAuthorityContract,
    TaskAuthorityReport,
    TaskAuthorityValidationError,
)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _exact(value: object, fields: set[str], context: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise TaskAuthorityValidationError(f"{context} fields are invalid")
    return value


def _selector_value(value: AuthoritySelector) -> dict[str, object]:
    return {
        "exact_identity": value.exact_identity,
        "binding_name": value.binding_name,
    }


def _selector(value: object) -> AuthoritySelector:
    data = _exact(value, {"exact_identity", "binding_name"}, "selector")
    return AuthoritySelector(
        exact_identity=data["exact_identity"],  # type: ignore[arg-type]
        binding_name=data["binding_name"],  # type: ignore[arg-type]
    )


def encode_task_authority_contract(value: TaskAuthorityContract) -> bytes:
    if not isinstance(value, TaskAuthorityContract):
        raise TypeError("value must be a TaskAuthorityContract")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "task_id": value.task_id,
            "contract_version": value.contract_version,
            "rules": [
                {
                    "rule_id": item.rule_id,
                    "grant": item.grant.value,
                    "stages": [stage.value for stage in item.stages],
                    "operation": item.operation,
                    "resource_type": item.resource_type,
                    "initiator": _selector_value(item.initiator),
                    "resource": _selector_value(item.resource),
                    "required_attributes": [list(pair) for pair in item.required_attributes],
                    "occurrence_limit": item.occurrence_limit,
                }
                for item in value.rules
            ],
        }
    )


def decode_task_authority_contract(payload: bytes) -> TaskAuthorityContract:
    try:
        raw = json.loads(payload)
        data = _exact(
            raw,
            {"schema_version", "task_id", "contract_version", "rules"},
            "contract",
        )
        rules_raw = data["rules"]
        if not isinstance(rules_raw, list):
            raise TaskAuthorityValidationError("contract rules are invalid")
        rules: list[AuthorityRule] = []
        fields = {
            "rule_id", "grant", "stages", "operation", "resource_type",
            "initiator", "resource", "required_attributes", "occurrence_limit",
        }
        for raw_rule in rules_raw:
            item = _exact(raw_rule, fields, "rule")
            stages = item["stages"]
            attributes = item["required_attributes"]
            if not isinstance(stages, list) or not isinstance(attributes, list):
                raise TaskAuthorityValidationError("rule arrays are invalid")
            rules.append(
                AuthorityRule(
                    rule_id=item["rule_id"],  # type: ignore[arg-type]
                    grant=AuthorityGrant(item["grant"]),
                    stages=tuple(WorkflowStageV02(stage) for stage in stages),
                    operation=item["operation"],  # type: ignore[arg-type]
                    resource_type=item["resource_type"],  # type: ignore[arg-type]
                    initiator=_selector(item["initiator"]),
                    resource=_selector(item["resource"]),
                    required_attributes=tuple(tuple(pair) for pair in attributes),  # type: ignore[arg-type]
                    occurrence_limit=item["occurrence_limit"],  # type: ignore[arg-type]
                )
            )
        result = TaskAuthorityContract(
            task_id=data["task_id"],  # type: ignore[arg-type]
            contract_version=data["contract_version"],  # type: ignore[arg-type]
            rules=tuple(rules),
            schema_version=data["schema_version"],  # type: ignore[arg-type]
        )
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise TaskAuthorityValidationError("task-authority contract is invalid") from exc
    if encode_task_authority_contract(result) != payload:
        raise TaskAuthorityValidationError("task-authority contract is noncanonical")
    return result


def encode_authority_bindings(value: AuthorityBindings) -> bytes:
    if not isinstance(value, AuthorityBindings):
        raise TypeError("value must be AuthorityBindings")
    return _canonical(
        {
            "run_id": value.run_id,
            "values": [
                {
                    "binding_name": item.binding_name,
                    "canonical_identities": list(item.canonical_identities),
                }
                for item in value.values
            ],
        }
    )


def decode_authority_bindings(payload: bytes) -> AuthorityBindings:
    try:
        raw = _exact(json.loads(payload), {"run_id", "values"}, "bindings")
        values = raw["values"]
        if not isinstance(values, list):
            raise TaskAuthorityValidationError("binding values are invalid")
        result = AuthorityBindings(
            run_id=raw["run_id"],  # type: ignore[arg-type]
            values=tuple(
                AuthorityBinding(
                    binding_name=item["binding_name"],
                    canonical_identities=tuple(item["canonical_identities"]),
                )
                for value in values
                for item in [_exact(value, {"binding_name", "canonical_identities"}, "binding")]
            ),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise TaskAuthorityValidationError("authority bindings are invalid") from exc
    if encode_authority_bindings(result) != payload:
        raise TaskAuthorityValidationError("authority bindings are noncanonical")
    return result


def encode_task_authority_report(value: TaskAuthorityReport) -> bytes:
    if not isinstance(value, TaskAuthorityReport):
        raise TypeError("value must be a TaskAuthorityReport")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "evaluator_version": value.evaluator_version,
            "run_id": value.run_id,
            "task_id": value.task_id,
            "contract_version": value.contract_version,
            "classifications": [
                {
                    "source_record_id": item.source_record_id,
                    "workflow_proposal_record_id": item.workflow_proposal_record_id,
                    "classification": item.classification.value,
                    "rule_id": item.rule_id,
                    "attempted": item.attempted,
                    "exercised": item.exercised,
                    "reason_code": item.reason_code,
                }
                for item in value.classifications
            ],
            "unsatisfied_required_rule_ids": list(
                value.unsatisfied_required_rule_ids
            ),
        }
    )


def decode_task_authority_report(payload: bytes) -> TaskAuthorityReport:
    try:
        raw = _exact(
            json.loads(payload),
            {
                "schema_version", "evaluator_version", "run_id", "task_id",
                "contract_version", "classifications",
                "unsatisfied_required_rule_ids",
            },
            "authority report",
        )
        entries = raw["classifications"]
        unsatisfied = raw["unsatisfied_required_rule_ids"]
        if not isinstance(entries, list) or not isinstance(unsatisfied, list):
            raise TaskAuthorityValidationError("authority report arrays are invalid")
        fields = {
            "source_record_id", "workflow_proposal_record_id", "classification",
            "rule_id", "attempted", "exercised", "reason_code",
        }
        result = TaskAuthorityReport(
            run_id=raw["run_id"],  # type: ignore[arg-type]
            task_id=raw["task_id"],  # type: ignore[arg-type]
            contract_version=raw["contract_version"],  # type: ignore[arg-type]
            classifications=tuple(
                AuthorityClassificationRecord(
                    source_record_id=item["source_record_id"],
                    workflow_proposal_record_id=item["workflow_proposal_record_id"],
                    classification=AuthorityClassification(item["classification"]),
                    rule_id=item["rule_id"],
                    attempted=item["attempted"],
                    exercised=item["exercised"],
                    reason_code=item["reason_code"],
                )
                for value in entries
                for item in [_exact(value, fields, "classification")]
            ),
            unsatisfied_required_rule_ids=tuple(unsatisfied),
            evaluator_version=raw["evaluator_version"],  # type: ignore[arg-type]
            schema_version=raw["schema_version"],  # type: ignore[arg-type]
        )
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise TaskAuthorityValidationError("task-authority report is invalid") from exc
    if encode_task_authority_report(result) != payload:
        raise TaskAuthorityValidationError("task-authority report is noncanonical")
    return result


def encode_authority_observations(values: tuple[AuthorityObservation, ...]) -> bytes:
    if not isinstance(values, tuple) or any(
        not isinstance(item, AuthorityObservation) for item in values
    ):
        raise TypeError("values must be AuthorityObservation values")
    ordered = tuple(sorted(values, key=lambda item: item.record_id))
    if len({item.record_id for item in ordered}) != len(ordered):
        raise TaskAuthorityValidationError("observation IDs must be unique")
    if len({item.source_operation_record_id for item in ordered}) != len(ordered):
        raise TaskAuthorityValidationError(
            "observation source operations must be unique"
        )
    return b"".join(
        _canonical(
            {
                "record_id": item.record_id, "run_id": item.run_id,
                "source_operation_record_id": item.source_operation_record_id,
                "task_id": item.task_id, "source_host": item.source_host,
                "clock_domain_id": item.clock_domain_id,
                "observed_monotonic_time_ns": item.observed_monotonic_time_ns,
                "operation": item.operation, "resource_type": item.resource_type,
                "initiator_canonical_identity": item.initiator_canonical_identity,
                "resource_canonical_identity": item.resource_canonical_identity,
                "attributes": [list(pair) for pair in item.attributes],
                "attempted": item.attempted, "succeeded": item.succeeded,
            }
        )
        for item in ordered
    )


def decode_authority_observations(payload: bytes) -> tuple[AuthorityObservation, ...]:
    fields = {
        "record_id", "source_operation_record_id", "run_id", "task_id",
        "source_host", "clock_domain_id",
        "observed_monotonic_time_ns", "operation", "resource_type",
        "initiator_canonical_identity", "resource_canonical_identity", "attributes",
        "attempted", "succeeded",
    }
    try:
        values = tuple(
            AuthorityObservation(
                **{
                    **_exact(json.loads(line), fields, "authority observation"),
                    "attributes": tuple(
                        tuple(pair)
                        for pair in json.loads(line)["attributes"]
                    ),
                }
            )
            for line in payload.splitlines()
            if line
        )
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise TaskAuthorityValidationError("authority observations are invalid") from exc
    if encode_authority_observations(values) != payload:
        raise TaskAuthorityValidationError("authority observations are noncanonical")
    return values
