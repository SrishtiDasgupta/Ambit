from __future__ import annotations

import os
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.process_sensor_calibration_campaign import (
    build_functional_candidate_campaign,
    build_screening_sentinel_campaign,
)
from src.ambit.process_sensor_calibration_campaign_run import (
    execute_calibration_campaign,
)
from src.ambit.process_sensor_calibration_campaign_run_plan import (
    CalibrationCampaignRunPlanConfiguration,
    make_calibration_campaign_run_plan_builder,
)
from src.ambit.process_sensor_calibration_campaign_validation import (
    validate_calibration_campaign_artifacts,
)
from src.ambit.process_sensor_calibration_screening_run import (
    execute_calibration_screening_campaign,
)
from src.ambit.process_sensor_calibration_screening_validation import (
    validate_calibration_screening_artifacts,
)
from src.ambit.process_sensor_calibration_linux import (
    LinuxCalibrationConfiguration,
    make_linux_calibration_executor,
)
from src.ambit.process_sensor_calibration_linux_system import (
    SystemLinuxBackendConfiguration,
    SystemLinuxCalibrationBackend,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationTraceDisposition,
)
from src.ambit.schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignTermination,
)
from src.ambit.schemas.process_sensor_calibration_screening import (
    CalibrationScreeningTermination,
)
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.storage.json_process_sensor_calibration import (
    read_calibration_provenance,
)
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    read_calibration_campaign_outcome,
    read_calibration_campaign_plan,
)
from src.ambit.storage.json_process_sensor_calibration_screening import (
    read_calibration_screening_outcome,
)
from src.ambit.storage.json_run_artifacts import sha256_file


pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="requires the privileged Linux/libbpf calibration environment",
)

OPT_IN = "AMBIT_RUN_PRIVILEGED_FUNCTIONAL_CAMPAIGN"
SCREENING_OPT_IN = "AMBIT_RUN_PRIVILEGED_SCREENING_SENTINEL_CAMPAIGN"


def required_file(variable: str) -> Path:
    configured = os.environ.get(variable)
    if not configured:
        pytest.fail(f"set {variable} for privileged functional calibration")
    path = Path(configured).resolve()
    if not path.is_file():
        pytest.fail(f"{variable} is not a file: {path}")
    return path


def ref(identifier: str, version: str = "0.1") -> VersionedReference:
    return VersionedReference(identifier, version)


class Clock:
    def __init__(self) -> None:
        self.value = datetime.now(timezone.utc)

    def __call__(self) -> datetime:
        current = self.value
        self.value += timedelta(microseconds=1)
        return current


def test_real_functional_campaign_seals_all_36_clean_runs() -> None:
    if os.environ.get(OPT_IN) != "1":
        pytest.skip(f"set {OPT_IN}=1 only for the privileged campaign run")
    assert os.geteuid() == 0, "privileged functional campaign must run as root"

    collector = required_file("AMBIT_LINUX_CALIBRATION_COLLECTOR")
    bpf_object = required_file("AMBIT_LINUX_CALIBRATION_BPF_OBJECT")
    workload = required_file("AMBIT_LINUX_CALIBRATION_WORKLOAD")
    launcher = required_file("AMBIT_LINUX_CALIBRATION_LAUNCHER")
    cgroup_probe = required_file("AMBIT_LINUX_CALIBRATION_CGROUP_PROBE")
    bpftool = required_file("AMBIT_BPFTOOL")
    output_parent = Path(
        os.environ.get("AMBIT_LINUX_CALIBRATION_OUTPUT_ROOT", "/var/tmp")
    ).resolve()
    assert output_parent.is_dir()
    retained = Path(
        tempfile.mkdtemp(prefix="ambit-functional-campaign-", dir=output_parent)
    )
    print(f"retained functional-campaign evidence: {retained}")

    backend = SystemLinuxCalibrationBackend(
        SystemLinuxBackendConfiguration(
            launcher_executable=launcher,
            cgroup_probe_executable=cgroup_probe,
            bpftool_executable=bpftool,
            boot_id_path=Path("/proc/sys/kernel/random/boot_id"),
            kernel_btf_path=Path("/sys/kernel/btf/vmlinux"),
            launch_timeout_seconds=10,
        )
    )
    inventory_before = backend.bpf_inventory()
    clock = Clock()
    campaign = build_functional_candidate_campaign(
        campaign_id=f"white-lion-functional-{uuid.uuid4().hex}",
        created_at_utc=clock(),
    )
    run_plan_builder = make_calibration_campaign_run_plan_builder(
        CalibrationCampaignRunPlanConfiguration(
            task=ref("process-sensor-calibration-cell"),
            contract=ref("process-sensor-calibration-contract"),
            result_validator=ref("process-sensor-calibration-validator"),
            decision_policy=ref("fixed-functional-calibration-campaign"),
            runtime_profile=ref("white-lion-direct-root-calibration"),
            collector_version=ref("process-lifecycle-collector"),
            workload_version=ref("process-stress-workload"),
            launcher_version=ref("linux-calibration-launcher"),
            cgroup_probe_version=ref("linux-cgroup-identity-probe"),
            run_label_prefix="white_lion_process_functional",
        )
    )
    executor = make_linux_calibration_executor(
        LinuxCalibrationConfiguration(
            collector_executable=collector,
            bpf_object=bpf_object,
            workload_executable=workload,
            cgroup_parent=Path("/sys/fs/cgroup"),
            cluster_name="white-lion",
            readiness_timeout_seconds=10,
            stop_timeout_seconds=15,
            collector_version=ref("process-lifecycle-collector"),
            validator_version=ref("process-sensor-calibration-validator"),
        ),
        backend=backend,
        clock=clock,
    )

    final = execute_calibration_campaign(
        root=retained,
        plan=campaign,
        run_plan_builder=run_plan_builder,
        executor=executor,
        clock=clock,
    )

    stored_plan = read_calibration_campaign_plan(final / "campaign-plan.json")
    outcome = read_calibration_campaign_outcome(final / "campaign-outcome.json")
    validate_calibration_campaign_artifacts(stored_plan, outcome)
    assert stored_plan == campaign
    assert outcome.termination is CalibrationCampaignTermination.COMPLETED
    assert outcome.planned_runs == outcome.attempted_runs == outcome.clean_runs == 36
    assert outcome.stopping_run_id is None
    assert [item.run_id for item in outcome.runs] == [
        item.run_id for item in campaign.entries
    ]
    assert not final.with_name(f"{campaign.campaign_id}.partial").exists()
    assert backend.bpf_inventory() == inventory_before

    for entry, indexed in zip(campaign.entries, outcome.runs, strict=True):
        assert indexed.ordinal == entry.ordinal
        assert indexed.trace_disposition is CalibrationTraceDisposition.CLEAN
        run = final / indexed.relative_path
        assert indexed.run_outcome_sha256 == sha256_file(run / "run-outcome.json")
        assert indexed.calibration_validation_sha256 == sha256_file(
            run / "derived/calibration-validation.json"
        )
        provenance = read_calibration_provenance(run / "raw/provenance.json")
        assert not Path(provenance.target_cgroup_path).exists()
        assert not Path(provenance.workload_cgroup_path).exists()


def test_real_screening_sentinel_campaign_records_all_54_measurements() -> None:
    if os.environ.get(SCREENING_OPT_IN) != "1":
        pytest.skip(f"set {SCREENING_OPT_IN}=1 only for the privileged screening run")
    assert os.geteuid() == 0, "privileged screening campaign must run as root"

    collector = required_file("AMBIT_LINUX_CALIBRATION_COLLECTOR")
    bpf_object = required_file("AMBIT_LINUX_CALIBRATION_BPF_OBJECT")
    workload = required_file("AMBIT_LINUX_CALIBRATION_WORKLOAD")
    launcher = required_file("AMBIT_LINUX_CALIBRATION_LAUNCHER")
    cgroup_probe = required_file("AMBIT_LINUX_CALIBRATION_CGROUP_PROBE")
    bpftool = required_file("AMBIT_BPFTOOL")
    output_parent = Path(
        os.environ.get("AMBIT_LINUX_CALIBRATION_OUTPUT_ROOT", "/var/tmp")
    ).resolve()
    assert output_parent.is_dir()
    retained = Path(
        tempfile.mkdtemp(prefix="ambit-screening-sentinel-", dir=output_parent)
    )
    print(f"retained screening-sentinel evidence: {retained}")

    backend = SystemLinuxCalibrationBackend(
        SystemLinuxBackendConfiguration(
            launcher_executable=launcher,
            cgroup_probe_executable=cgroup_probe,
            bpftool_executable=bpftool,
            boot_id_path=Path("/proc/sys/kernel/random/boot_id"),
            kernel_btf_path=Path("/sys/kernel/btf/vmlinux"),
            launch_timeout_seconds=10,
        )
    )
    inventory_before = backend.bpf_inventory()
    clock = Clock()
    campaign = build_screening_sentinel_campaign(
        campaign_id=f"white-lion-screening-sentinel-{uuid.uuid4().hex}",
        created_at_utc=clock(),
    )
    run_plan_builder = make_calibration_campaign_run_plan_builder(
        CalibrationCampaignRunPlanConfiguration(
            task=ref("process-sensor-calibration-cell"),
            contract=ref("process-sensor-calibration-contract"),
            result_validator=ref("process-sensor-calibration-validator"),
            decision_policy=ref("fixed-screening-sentinel-campaign"),
            runtime_profile=ref("white-lion-direct-root-calibration"),
            collector_version=ref("process-lifecycle-collector"),
            workload_version=ref("process-stress-workload"),
            launcher_version=ref("linux-calibration-launcher"),
            cgroup_probe_version=ref("linux-cgroup-identity-probe"),
            run_label_prefix="white_lion_screening_sentinel",
        )
    )
    executor = make_linux_calibration_executor(
        LinuxCalibrationConfiguration(
            collector_executable=collector,
            bpf_object=bpf_object,
            workload_executable=workload,
            cgroup_parent=Path("/sys/fs/cgroup"),
            cluster_name="white-lion",
            readiness_timeout_seconds=10,
            stop_timeout_seconds=15,
            collector_version=ref("process-lifecycle-collector"),
            validator_version=ref("process-sensor-calibration-validator"),
        ),
        backend=backend,
        clock=clock,
    )

    final = execute_calibration_screening_campaign(
        root=retained,
        plan=campaign,
        run_plan_builder=run_plan_builder,
        executor=executor,
        clock=clock,
    )

    stored_plan = read_calibration_campaign_plan(final / "campaign-plan.json")
    outcome = read_calibration_screening_outcome(final / "screening-outcome.json")
    validate_calibration_screening_artifacts(stored_plan, outcome)
    print(
        "screening summary: "
        f"clean={outcome.clean_runs} "
        f"detected_incomplete={outcome.detected_incomplete_runs} "
        f"unqualified={outcome.unqualified_runs}"
    )
    assert stored_plan == campaign
    assert outcome.termination is CalibrationScreeningTermination.COMPLETED
    assert outcome.planned_runs == outcome.attempted_runs == 54
    assert outcome.clean_runs + outcome.detected_incomplete_runs == 54
    assert outcome.unqualified_runs == 0
    assert outcome.stopping_run_id is None
    assert [item.run_id for item in outcome.runs] == [
        item.run_id for item in campaign.entries
    ]
    assert not final.with_name(f"{campaign.campaign_id}.partial").exists()
    assert backend.bpf_inventory() == inventory_before

    for entry, indexed in zip(campaign.entries, outcome.runs, strict=True):
        assert indexed.ordinal == entry.ordinal
        run = final / indexed.relative_path
        assert indexed.run_outcome_sha256 == sha256_file(run / "run-outcome.json")
        assert indexed.calibration_validation_sha256 == sha256_file(
            run / "derived/calibration-validation.json"
        )
        provenance = read_calibration_provenance(run / "raw/provenance.json")
        assert not Path(provenance.target_cgroup_path).exists()
        assert not Path(provenance.workload_cgroup_path).exists()
