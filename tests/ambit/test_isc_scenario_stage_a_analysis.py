from src.ambit.isc_scenario_stage_a_analysis import scheduler_fields, scoped_copy_opens


def test_scheduler_fields_preserve_session_and_dependency():
    row = ("JobId=15214 JobName=isc-a1-child UserId=user_srishti(39200065) "
           "SubmitTime=2026-12-04T18:02:03 AllocNode:Sid=white-lion-node4:944143 "
           "Dependency=afterok:15213(unfulfilled)")
    result = scheduler_fields(row)
    assert result["AllocNode:Sid"] == "white-lion-node4:944143"
    assert result["SubmitTime"] == "2026-12-04T18:02:03"
    assert result["Dependency"] == "afterok:15213(unfulfilled)"


def test_copy_open_join_requires_the_process_path_and_interval():
    from types import SimpleNamespace
    def open_record(pid, begin, end, path):
        return SimpleNamespace(tgid=pid, entry_boot_ns=begin, exit_boot_ns=end,
                               input_path=path.encode(), resolved_path=b"", result=3,
                               inode=5, device_major=0, device_minor=42, mount_id=50)
    rows = [(1, open_record(99, 2, 4, "/source")),
            (2, open_record(10, 2, 7, "/source")),
            (3, open_record(10, 2, 4, "/other")),
            (4, open_record(10, 2, 4, "/source")),
            (5, open_record(10, 4, 5, "/dest"))]
    assert [r["ordinal"] for r in scoped_copy_opens(rows,10,2,5,("/source","/dest"))] == [4,5]
