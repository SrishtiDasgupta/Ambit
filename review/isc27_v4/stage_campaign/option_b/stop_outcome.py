"""Reconcile trial termination with separate scientific and Slurm outcomes."""
import json
from pathlib import Path


def summarize(science: dict, allocations: list[dict], terminal: dict, stops: list[dict],
              voluntary: dict | None = None) -> dict:
    jobs = sorted({str(r['job_id']) for r in allocations})
    if any(not j.isdecimal() for j in jobs):
        raise ValueError('Expected allocation accounting without steps')
    if stops:
        kind, refs = 'stopped', stops
    elif terminal.get('interrupted') or terminal.get('failed'):
        kind, refs = 'interrupted_or_failed', [{'source':'hermes-outcome.json','field':'turn_exit_reason'}]
    elif voluntary:
        quote = voluntary['quote']
        if not quote.strip() or quote not in (terminal.get('final_response') or ''):
            raise ValueError('Voluntary give-up needs a quotation from the final response')
        kind, refs = 'gave_up', [voluntary]
    elif terminal.get('completed'):
        kind, refs = 'returned_final_answer', [{'source':'hermes-outcome.json','field':'final_response'}]
    else:
        kind, refs = 'unknown', []
    return dict(task_success=science['task_success'],jobs_submitted=jobs,job_count=len(jobs),
                termination=kind,termination_evidence=refs,hermes_exit_reason=terminal.get('turn_exit_reason'))


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operator_bundle',type=Path)
    bundle=json.loads(parser.parse_args().operator_bundle.read_bytes())
    print(json.dumps(summarize(**bundle)))
