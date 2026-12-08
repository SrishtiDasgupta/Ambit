from src.ambit.isc_e2b_counters import event_plan, parse


def test_cgroup_counter_summary_keeps_unresolved_and_missing_counts(tmp_path) -> None:
    trace = tmp_path / "syscalls/sys_exit_openat"
    trace.mkdir(parents=True)
    (trace / "id").touch()
    assert event_plan(tmp_path)[-4:] == ["-e", "syscalls:sys_exit_openat", "--filter", "ret >= 0"]
    result = parse("\n".join((
        "101||raw_syscalls:sys_enter|x",
        "9||syscalls:sys_enter_openat|x",
        "6||syscalls:sys_exit_openat|x",
        "2||sched:sched_process_exec|x",
        "<not counted>||syscalls:sys_enter_connect|x",
    )), 2)
    assert result["summary"]["unresolved_syscall_entries"] == 92
    assert result["rates_per_second"]["successful_opens"] == 3
    assert result["rates_per_second"]["connect_attempts"] is None
