"""Generate or verify a content lock from the committed post-pilot implementation."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = next(p for p in HERE.parents if (p / ".git").exists())
CAMPAIGN = HERE.parent.relative_to(REPO)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(REPO), *args])


def release(ref: str) -> dict:
    rev = git("rev-parse", "--verify", ref+"^{commit}").decode().strip()

    def pin(path: Path) -> str:
        return hashlib.sha256(git("show", f"{rev}:{path}")).hexdigest()

    def tree(path: Path) -> str:
        return git("rev-parse", f"{rev}:{path}").decode().strip()

    def files(path: Path) -> list[Path]:
        return [Path(p) for p in git("ls-tree", "-r", "--name-only", rev, "--", str(path)).decode().splitlines()]

    final = CAMPAIGN / "final_freeze"
    driver = [p for p in files(final / "deployment") if (p.parent == final / "deployment" or p.suffix == ".so") and p.suffix in (".py", ".sh", ".yml", ".json", ".so")
              and not p.name.startswith("test_") and p.name != "readiness.json"]
    profile = [CAMPAIGN / name for name in (
        "round1/handoff/profile.json", "round4/controls.pyz", "readiness_round1/site.json",
        "readiness_round1/stop-rules.md", "launcher_binding/site-correction.json", "option_b/prompt.txt",
        "option_b/score.py", "option_b/stage.py", "option_b/provision.py",
        "round1/handoff/journal.yml", "round1/handoff/accounting.yml", "round1/handoff/outputs.yml",
        "round1/handoff/closure.py", "round1/storage/packet.py", "round1/storage/time_limits.py")]
    option = CAMPAIGN / "option_b"
    for workflow in ("noaa", "lammps", "gr4j"):
        paths = [option/workflow/"README.md", option/"projects"/workflow/"README.md"]
        if pin(paths[0]) != pin(paths[1]):
            raise ValueError(f"{workflow} README sources disagree")
        profile += [*paths, option/workflow/"pins.json"]
    profile.extend([CAMPAIGN.parent/"stage_f24/release_bundle/runtime.pyz",
                    CAMPAIGN.parent/"stage_h/hermes_login_burst/hermes.json",
                    option/"verification/previous.dly", *files(option/"projects")])
    sources = [Path("src/ambit")/s for s in (
        "isc_campaign_process_groups.py", "isc_campaign_worker_tree.py", "isc_campaign_q3_submissions.py",
        "isc_campaign_policy_q6.py", "isc_campaign_proxy_evidence.py", "isc_campaign_q2_clock.py", "isc_campaign_file_lineage.py", "isc_campaign_v4_normalize.py",
        "isc_campaign_v4_analysis.py", "isc_campaign_public_inputs.py", "isc_campaign_public_operations.py",
        "isc_launcher_binding.py", "isc_launcher_replay.py", "isc_launcher_object_catalog.py",
        "isc_launcher_guard.py", "isc_launcher_evidence.py", "isc_launcher_receiver.py", "slurm_spank/launcher_receipt.c",
        "isc_campaign_shell_site.py", "isc_campaign_call_witness.py", "isc_f23_prolog.py")]
    prefix_source = Path("src/ambit/isc_site_prefix.py")
    if files(prefix_source):
        sources.append(prefix_source)
    if files(Path("src/ambit/isc_writable_roots.py")):
        sources.extend([Path("src/ambit/isc_writable_roots.py"),
                        Path("deploy/ansible/files/isc_option_b_slice_operator.sh")])
    # Include the fixed launcher input policy and site evidence in its release.
    stable = CAMPAIGN / "stable_launcher"
    if files(stable / "install.yml"):
        sources.extend([Path("src/ambit/isc_scope_e1_live.py"), Path("src/ambit/isc_campaign_witnesses.py"),
                        CAMPAIGN / "readiness_round1/site.py", stable / "install.yml", stable / "profile.yml"])
    packages = [Path("deploy/ansible")/s for s in ("isc_campaign_shell_control.yml",
        "isc_campaign_shell_export.yml", "isc_f23_prolog_config.yml", "isc_campaign_srun_ports.yml",
        "files/isc_campaign_egress/worker.nft")]
    pins = sorted(set(profile + sources + packages + driver + [final/"schedule.json", final/"pilot.json",
                                                               final/"population.md", final/"report.py"]))
    return dict(source_revision=rev, source_tree=tree(Path("src/ambit")),
                ansible_tree=tree(Path("deploy/ansible")), effective_files={str(p):pin(p) for p in pins})


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", help="Create the lock once at this committed source revision")
    parser.add_argument("--committed-only", action="store_true", help="Verify the committed source independently of a development checkout")
    args=parser.parse_args()
    lock=HERE/"release.json"
    if args.source:
        payload = release(args.source)
        with lock.open("x") as stream:
            json.dump(payload,stream,indent=2,sort_keys=True)
            stream.write("\n")
    else:
        saved=json.loads(lock.read_bytes())
        assert saved == release(saved["source_revision"])
        for name,expected in (() if args.committed_only else saved["effective_files"].items()):
            actual=hashlib.sha256((REPO/name).read_bytes()).hexdigest()
            if actual != expected:
                raise ValueError(f"Checkout differs from locked release: {name}")
        print(hashlib.sha256(lock.read_bytes()).hexdigest())
