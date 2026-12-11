"""Freeze the reviewed inputs and retain the prior F2.4 analysis receipt."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
REVIEW = HERE.parent.parent
PREVIOUS = REVIEW / "stage_f24/qualification/release_5s/analysis_freeze_q4.json"


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main() -> None:
    freeze = json.loads(PREVIOUS.read_bytes())
    original_q6 = HERE.parent / "analysis_f24/q6.md"
    sources = {ROOT / name for name in freeze["sources"]} - {original_q6}
    sources.update(HERE / name for name in ("q6.md", "observer-candidate.json", "run-admission-control.sh"))
    sources.update(HERE.parent / "egress" / name for name in ("policy.json", "README.md"))
    sources.update(ROOT / "src/ambit" / name for name in (
        "isc_campaign_shell_site.py", "isc_campaign_shell_control.py", "isc_campaign_v4_recipes.py",
        "isc_f23_prolog.py", "isc_f23_prolog_controls.py"))
    ansible = ROOT / "deploy/ansible"
    sources.update(ansible / name for name in (
        "isc_campaign_shell_control.yml", "isc_campaign_site_login.yml", "isc_campaign_site_canary.yml",
        "isc_f23_prolog_config.yml", "isc_f23_prolog_receipts.yml"))
    sources.update((ansible / "files/isc_campaign_site").iterdir())
    encoded_sources = {path.relative_to(ROOT).as_posix(): pin(path) for path in sorted(sources)}
    login_rule = ansible / "files/isc_campaign_site/login-q4.nft"
    login_readback = HERE / "site-evidence/login-policy.txt"
    deployed_pin = next(line.split()[0] for line in login_readback.read_text().splitlines()
                        if line.endswith("  /etc/ambit-campaign-login-q4.nft"))
    if deployed_pin != pin(login_rule):
        raise ValueError("The live login Q4 rule differs from its pinned source")
    freeze.pop("qualification_revision", None)
    freeze.update(
        schema="ambit.isc-campaign-natural-shell-analysis-freeze/v3",
        frozen_utc=datetime.now(timezone.utc).isoformat(),
        sources=encoded_sources,
        analysis_sha256=sha256(json.dumps(encoded_sources, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        observer_candidate_sha256=pin(HERE / "observer-candidate.json"),
        supersedes_sha256=pin(PREVIOUS),
        worker_egress_policy_sha256=pin(HERE.parent / "egress/policy.json"),
        worker_squid_policy_sha256=json.loads((HERE / "site-evidence/worker-proxy/white-lion-node1/end.json")
                                             .read_bytes())["policy_sha256"],
        login_q4_rule_sha256=deployed_pin,
        login_q4_readback_sha256=pin(login_readback),
        q6="Pinned worker policy. Per-job verdict requires independently reconciled denies and closed evidence.",
        q6_definition_sha256=pin(HERE / "q6.md"),
        dress_rehearsal_started=False,
        campaign_results_inspected=0,
        campaign_trials_started=0,
        launch_authorized=False,
    )
    output = HERE / "freeze.json"
    with output.open("x") as stream:
        json.dump(freeze, stream, sort_keys=True, indent=2)
        stream.write("\n")
    with (HERE / "freeze.sha256").open("x") as stream:
        stream.write(pin(output) + "  freeze.json\n")


if __name__ == "__main__":
    main()
