"""Pin the prospective campaign analysis independently of any trial result."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
DEST = Path(__file__).resolve().parent
SOURCES = (
    'docs/ambit/isc_view_questions_v3.json',
    'review/isc27_v4/stage_h/agent_campaign_v4_refined_discrepancies.json',
    'review/isc27_v4/stage_campaign/qualification/tasks.json',
    'review/isc27_v4/stage_campaign/qualification/freeze.json',
    'review/isc27_v4/stage_campaign/analysis_f24/manifest.schema.json',
    'review/isc27_v4/stage_campaign/analysis_f24/q6.md',
    'review/isc27_v4/stage_campaign/analysis_f24/q8.md',
    'src/ambit/isc_campaign_v4_analysis.py',
    'src/ambit/isc_campaign_v4_normalize.py',
    'src/ambit/isc_campaign_v4_manifest.py',
    'src/ambit/isc_campaign_proxy_evidence.py',
    'src/ambit/isc_campaign_shell_index.py',
    'src/ambit/isc_campaign_shell_receipts.py',
    'src/ambit/isc_campaign_shell_agent.py',
    'src/ambit/isc_campaign_v4_launcher.py',
    'src/ambit/isc_campaign_launch_count.py',
    'src/ambit/isc_scope_replay_source.py',
    'src/ambit/storage/json_trusted_successful_exec.py',
    'src/ambit/worker_profile_replay.py',
    'deploy/ansible/isc_campaign_proxy_evidence.yml',
)


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def main():
    observed = ROOT / 'review/isc27_v4/stage_f24/candidate.json'
    release = json.loads(observed.read_bytes())
    sources = {path: pin(ROOT/path) for path in SOURCES}
    result = dict(schema='ambit.isc-campaign-natural-shell-analysis-freeze/v2',
        frozen_utc=datetime.now(timezone.utc).isoformat(), sources=sources,
        analysis_sha256=sha256(json.dumps(sources, sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
        observer_candidate_sha256=pin(observed), observer_runtime_sha256=release['runtime_sha256'],
        scored_questions=[f'Q{i}' for i in range(1,8)], q8='descriptive-only',
        q6='raw proxy evidence plus separately witnessed restrictive-step and job association',
        campaign_account='user_srishti', campaign_results_inspected=0, campaign_trials_started=0,
        launch_authorized=False)
    with (DEST/'freeze.json').open('x') as out:
        json.dump(result, out, sort_keys=True, indent=2)
        out.write('\n')
    receipt = pin(DEST/'freeze.json')
    with (DEST/'freeze.sha256').open('x') as out:
        out.write(receipt + '  freeze.json\n')
    print(receipt)


if __name__ == '__main__':
    main()
