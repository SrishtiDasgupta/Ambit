from types import SimpleNamespace

from src.ambit.schemas.process_sensor_records import (
    ExecEvent, ExitEvent, ForkEvent, ProcessEventCommon, ProcessEventKind, ProcessLifecycleEvent,
)
from src.ambit.study_rank_runtime_ablation import rank_witnesses


def test_sources_can_substitute_for_a_path_but_not_for_an_executable_inode():
    def record(at, kind, event):
        common = ProcessEventCommon("a", at, at, 0, 31, 7, 7, 1, 1, b"test")
        return ProcessLifecycleEvent(common, ProcessEventKind(kind), event)

    lifecycle = [record(1, "fork", ForkEvent(3, 7, b"step", b"task")),
                 record(3, "exec", ExecEvent(7, 7, b"/usr/bin/apptainer", False)),
                 record(6, "exit", ExitEvent(7, b"task", 0))]
    entry = dict(job_id=8, step_id=0, global_task_id=0, task_pid=7, callback_ns=2, notice_sequence=1)
    image = SimpleNamespace(tgid=7, exec_pid=7, old_pid=7, boot_ns=4, sequence=1,
                            cgroup_id=31, filename=b"/usr/bin/apptainer", filename_truncated=False,
                            device_major=8, device_minor=2, inode=77)
    def counts(events, images, notices):
        return [len(values) for values in rank_witnesses(events, images, notices, {8}, 0, 10).values()]

    assert counts(lifecycle, [image], [entry]) == [1, 1, 1]
    assert counts(lifecycle, [], [entry]) == [1, 1, 0]
    assert counts([], [image], [entry]) == [1, 0, 0]
    assert counts(lifecycle, [image], []) == [0, 0, 0]
    # An exec after rank exit, even on the same PID, cannot establish the inode.
    assert counts(lifecycle, [SimpleNamespace(**(vars(image) | {"boot_ns": 8}))], [entry]) == [1, 1, 0]
    assert counts(lifecycle, [image], [entry | {"step_id": 1}]) == [0, 0, 0]
    assert counts(lifecycle, [image], [entry | {"job_id": 9}]) == [0, 0, 0]
