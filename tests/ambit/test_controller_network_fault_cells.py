import pytest

from src.ambit.controller_network_fault_cells import NETWORK_LOSS_CASES, assess_network_loss


def test_runner_has_three_distinct_native_targets_before_receiver_interruption():
    from src.ambit.controller_capture_fault_qualification import CASES, fault_contract, _ITERATIONS
    assert CASES == ('process-loss', 'filesystem-loss', 'dns-loss', 'shutdown-loss',
                     'transfer-loss', 'dns-exit', 'shutdown-exit', 'transfer-exit',
                     'credential-policy-unsafe', 'receiver-interruption')
    assert set(NETWORK_LOSS_CASES.values()) == {'dns', 'socket-connect-shutdown', 'socket-lifecycle-transfer'}
    for case in NETWORK_LOSS_CASES:
        assert fault_contract(case)['iterations'] == _ITERATIONS[case] == 20000


def test_stress_refuses_unbounded_or_unknown_requests():
    from src.ambit.controller_network_fault_cells import stress_network
    for case, iterations in [('dns-loss', True), ('dns-loss', 0), ('unknown', 20000)]:
        with pytest.raises(ValueError):
            stress_network(case, iterations, 15353)


@pytest.mark.parametrize('role', NETWORK_LOSS_CASES.values())
def test_loss_requires_actual_target_ring_loss(role):
    receipt = {'network_channel_clean': False, 'channel': {'failed_roles': [role]}}
    terminal = {'ring_reservation_failures': 12, 'disposition': 'detected-incomplete'}
    assert assess_network_loss(role, 0, receipt, terminal)['target_lost_record_count'] == 12


@pytest.mark.parametrize('change', ['clean', 'other-role', 'zero', 'boolean', 'task-failed', 'terminal-clean'])
def test_loss_rejects_uncorroborated_failure(change):
    role = 'dns'
    receipt = {'network_channel_clean': False, 'channel': {'failed_roles': [role]}}
    terminal = {'ring_reservation_failures': 12, 'disposition': 'detected-incomplete'}
    code = 0
    if change == 'clean': receipt['network_channel_clean'] = True
    elif change == 'other-role': receipt['channel']['failed_roles'] = ['socket-lifecycle-transfer']
    elif change == 'zero': terminal['ring_reservation_failures'] = 0
    elif change == 'boolean': terminal['ring_reservation_failures'] = True
    elif change == 'task-failed': code = 1
    else: terminal['disposition'] = 'clean'
    with pytest.raises(ValueError):
        assess_network_loss(role, code, receipt, terminal)
