"""Orchestrate pinned offline propagation replay and regressions through Ansible."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def main() -> None:
    action, directory, *parameters = sys.argv[1:]
    out = Path(directory)
    out.mkdir(mode=0o700)
    python = [sys.executable, "-B"]
    tests = ["tests/ambit/test_study_propagation.py", "tests/ambit/test_study_history.py",
             "tests/ambit/test_study_campaign.py", "tests/ambit/test_paper_rank_runtime_ablation.py",
             "tests/ambit/test_isc_propagation_release.py"]
    commands = {
        "baseline": {
            "arithmetic": [*python, "docs/ambit/audit_primary_policy_math.py"],
            "delivery": [*python, "-m", "docs.ambit.figures.policy_completion", "audit", str(out / "delivery.json")],
            "feedback": [*python, "-m", "docs.ambit.figures.feedback_continuation", "audit", str(out / "feedback.json")],
            "branch": [*python, "-m", "docs.ambit.figures.policy_decision_paths", "audit", str(out / "branch.json")],
            "rank": [*python, "-m", "src.ambit.study_rank_runtime_ablation", "temp"],
        },
        "red": {"tests": [*python, "-m", "pytest", "-q", tests[-1]]},
        "focused": {"tests": [*python, "-m", "pytest", "-q", "-rs", *tests]},
        "suite": {"tests": [*python, "-m", "pytest", "-q", "-rs", "tests/ambit"]},
        "suite-recheck": {"tests": [*python, "-m", "pytest", "-q",
            "tests/ambit/test_network_channel_phase_launcher.py::test_network_channel_phase_launcher_rejects_unknown_phase_before_ansible",
            "tests/ambit/test_white_lion_ansible_wrapper.py::test_wrapper_uses_one_validated_flexcluster_environment"]},
        "replay": {"replay": [*python, "-m", "src.ambit.study_campaign", "propagation",
                              "--contract", "docs/ambit/isc_propagation_v1.json", "--output", str(out / "result")]},
        "diagnose": {"diagnosis": [*python, "scripts/prepare_isc_propagation_gap_audit_v01.py",
                                     str(out / "gaps.json")]},
    }
    if action == "verify":
        left, right, baseline, receipt_pin, previous, previous_pin = parameters
        commands[action] = {"verification": [*python, "scripts/prepare_isc_propagation_acceptance_v01.py",
            left, right, baseline, str(out / "acceptance.json"), "--receipt-pin", receipt_pin,
            "--previous", previous, "--previous-pin", previous_pin]}
    elif action == "finalize":
        commands[action] = {"release": [*python, "scripts/prepare_isc_propagation_release_v02.py",
                                         *parameters, str(out / "manifest.json")]}
    elif parameters:
        raise ValueError("unexpected local run arguments")
    env = os.environ.copy()
    if action in {"focused", "red", "suite", "suite-recheck"}:
        for key in ("AMBIT_ANSIBLE_LIMIT", "FLEXCLUSTER_CONFIG", "ANSIBLE_CONFIG"):
            env.pop(key, None)
    results = {}
    for name, argv in commands[action].items():
        log = out / f"{name}.log"
        with log.open("xb") as stream:
            code = subprocess.run(argv, stdout=stream, stderr=subprocess.STDOUT, check=False, env=env).returncode
        results[name] = dict(argv=argv, returncode=code, log=str(log))
    products = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir()) if p.is_file()}
    release_sources = [*tests, "src/ambit/study_campaign.py", "src/ambit/study_propagation.py",
        "src/ambit/study_propagation_binding.py", "docs/ambit/isc_propagation_v1.json",
        "deploy/ansible/isc_propagation_local_v01.yml", "deploy/ansible/run_white_lion_ansible.sh",
        "scripts/prepare_isc_propagation_v01.py", "scripts/prepare_isc_propagation_acceptance_v01.py",
        "scripts/prepare_isc_propagation_release_v02.py"]
    existing_sources = [name for name in release_sources if Path(name).is_file()]
    receipt = dict(python=sys.version, results=results, sha256=products,
                   revision={name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in existing_sources})
    (out / "execution.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, sort_keys=True))
    if any(r["returncode"] for r in results.values()) and action != "red":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
