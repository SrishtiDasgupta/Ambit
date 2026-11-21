import pytest

from src.ambit.noaa_oisst_policy_report import native_activity, qualifies


def test_qualification_accepts_agreement_with_positive_evidence_in_each_profile():
    common = dict(route='staged', independent_exact_science=True, externally_verified_policy_ranks=list(range(8)),
                  native_worker_links_complete=True, native_worker_inputs_verified=True,
                  native_controller_archive_matches=True)
    file_loss = {'filesystem': 'incomplete', 'network-connect': 'clean',
                 'network-dns': 'clean', 'network-transfer': 'clean'}
    report = dict(study='agent', observed_trials=[dict(common, profile=profile) for profile in ('allow', 'deny')],
                  source_health={'node': {'status': file_loss}})
    assert qualifies(report)
    report['observed_trials'][1]['externally_verified_policy_ranks'].pop()
    assert not qualifies(report)


@pytest.mark.parametrize('phase,expected', [('workflow', 1), ('policy-probe', 0)])
def test_numeric_probe_is_separate_from_application_transfer(phase, expected):
    connection = dict(phase=phase, positive_transfers=[{'operation': op} for op in ('send', 'receive')],
                      same_process_noaa_dns_records=[3], address='205.167.25.171', port=443)
    actor = dict(role='direct', connects=[connection], job=77, rank=2, file_opens=[], rank_entry_sequence=5)
    activity = native_activity([actor])
    assert activity['archive_flows_by_actor'].get('direct', 0) == expected
    assert activity['numeric_tcp_policy_probes'] == 1 - expected
    assert activity['attributed_worker_ranks'] == [[77, 2]]
