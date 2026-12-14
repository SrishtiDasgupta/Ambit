"""Ownership composes across authenticated launcher edges and witnessed process trees."""
import pytest

from src.ambit.isc_campaign_v4_normalize import launcher_tree_owners
from src.ambit.isc_campaign_submission_guard import outside_launches


def process(image, job=None, step=None, calls=()):
    return dict(operation="exec", launcher_image=image, job=job, verified_job_scope=job,
                tree={"step": step} if step is not None else None, executor_calls=list(calls))


def edge(image, job, step=None, calls=()):
    return dict(exec=image, status="unique", job=job, edge="step" if step else "allocation",
                step=step, calls=list(calls))


def test_nested_steps_and_submissions_follow_actual_launcher_in_reverse_order():
    # A owns the allocation; B starts a step inside it from login.
    launches = [process('external', calls=['B']), process('nested', '10', '7'),
                process('submit', '10', '8'), process('child-launch', '20', 'batch')]
    decisions = [edge('child-launch', '20', '0'), edge('nested', '10', '8'),
                 edge('external', '10', '7', ['B'])]
    creators = {'10': (None, process('submit-A', calls=['A'])), '20': ('10', launches[2])}
    jobs, steps = launcher_tree_owners(creators, {}, decisions, launches)
    assert jobs == {'10': ['A'], '20': ['B']}
    assert steps == {('20','0'): ['B'], ('10','7'): ['B'], ('10','8'): ['B']}
    assert decisions[0]['calls'] == ['B']


@pytest.mark.parametrize('case', ['unplaced','different-generation','duplicate','guard','cycle','conflict'])
def test_unproven_launcher_cannot_borrow_allocation_owner(case):
    launcher = process('image', '1', 'batch')
    ops = [launcher]
    decision = edge('image', '1', '3')
    if case == 'unplaced':
        launcher['tree'] = None
    elif case == 'different-generation':
        launcher['launcher_image'] = 'another-image'
    elif case == 'duplicate':
        ops.append(launcher.copy())
    elif case == 'guard':
        decision['status'] = 'user-writable-location'
    elif case == 'cycle':
        launcher['tree']['step'] = '3'
    elif case == 'conflict':
        decision['calls'] = ['B']
    _, steps = launcher_tree_owners({'1': (None, process('submit', calls=['A']))}, {}, [decision], ops)
    assert not steps
    assert decision['calls'] == []


def test_worker_allocator_and_step_follow_source_job_even_for_another_allocation():
    parent = process('submit', calls=['A'])
    other = process('other', calls=['B'])
    allocator = process('allocate', '10', 'batch')
    launcher = process('launch', '22', 'batch')
    decisions = [edge('launch', '11', '2'), edge('allocate', '11')]
    jobs, steps = launcher_tree_owners({'10': (None, parent), '22': (None, other)},
                                     {}, decisions, [allocator, launcher])
    assert jobs['11'] == ['A']
    assert steps['11', '2'] == ['B']


def test_conflicting_allocation_proofs_stay_unknown_and_batch_inherits():
    submit = process('first', calls=['A'])
    allocator = process('second', calls=['A'])
    child = process('child', '10', 'batch')
    creators = {'10': (None, submit), '11': ('10', child)}
    decision = edge('second', '10', calls=['A'])
    jobs, _ = launcher_tree_owners(creators, {'10': []}, [decision], [allocator])
    assert not jobs
    assert decision['calls'] == []
    jobs, _ = launcher_tree_owners(creators, {'10': ['outside-launch']}, [], [])
    assert jobs == {'10': ['A'], '11': ['A']}


def test_batch_child_and_descendant_step_ignore_external_launchers():
    submit = process("submit-A", calls=["A"])
    child = process("child-submit", "10", "batch")
    worker = process("worker-launch", "20", "batch")
    external = dict(process("external", calls=["B"]), host="login",
                    filename="/usr/bin/srun", evidence={"ordinal": 1},
                    realtime_min_ns=1, realtime_max_ns=2)
    job = dict(job="10", start="1970-01-01T00:00:10", end="1970-01-01T00:00:20")
    decision = edge("worker-launch", "20", "0")
    diagnostics = {}
    jobs, steps = launcher_tree_owners(
        {"10": (None, submit), "20": ("10", child)},
        {"10": outside_launches(job, [external])}, [decision], [worker],
        ambiguities=diagnostics)
    assert jobs == {"10": ["A"], "20": ["A"]}
    assert steps == {("20", "0"): ["A"]}
    assert diagnostics == {}
    assert decision["calls"] == ["A"]


def test_numbered_step_without_launcher_receipt_cannot_inherit_allocation():
    submit = process("submit-A", calls=["A"])
    child = process("child-submit", "10", "7")
    diagnostics = {}
    jobs, steps = launcher_tree_owners(
        {"10": (None, submit), "20": ("10", child)}, {"10": []}, [], [],
        ambiguities=diagnostics)
    assert jobs == {"10": ["A"]}
    assert steps == {}
    assert diagnostics["20", None]["reason"] == "ambiguous"


def test_internal_numbered_launcher_inherits_and_external_launcher_uses_its_call():
    creators = {"10": (None, process("submit-A", calls=["A"]))}
    for launcher, owner in [(process("launch", "10", "batch"), "A"),
                            (process("launch", calls=["B"]), "B")]:
        child = process("child-submit", "10", "7")
        decisions = [edge("launch", "10", "7")]
        jobs, steps = launcher_tree_owners(
            dict(creators, **{"20": ("10", child)}), {},
            [dict(decisions[0], calls=[owner] if launcher["job"] is None else [])], [launcher])
        assert jobs["20"] == [owner]
        assert steps["10", "7"] == [owner]
