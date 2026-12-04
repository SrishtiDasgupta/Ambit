from src.ambit.isc_e1a_binding import bind, boot_interval, parse_snapshot


def test_snapshot_preserves_spaces_and_normalizes_slurm_dependency():
    snapshot = parse_snapshot(
        "JobId=15246 JobName=control UserId=user(1001) JobState=PENDING "
        "Dependency=afterok:15245(unfulfilled) SubmitTime=2026-12-04T20:00:00 "
        "AllocNode:Sid=white-lion-node4:18 Command=/shared/run space/job.sh "
        "WorkDir=/shared/run space"
    )
    assert snapshot["command"] == "/shared/run space/job.sh"
    assert snapshot["workdir"] == "/shared/run space"
    assert snapshot["dependency"] == "afterok:15245"
    assert snapshot["uid"] == 1001


def test_matching_colliding_processes_stays_ambiguous():
    snapshot = dict(host="node", submit_ns=100_000_000_000, name="job", command="/tmp/job.sh",
                    workdir="/tmp", dependency="afterok:15245", uid=1001)
    args = ("/usr/bin/sbatch", "--job-name=job", "--chdir=/tmp",
            "--dependency=afterok:15245", "/tmp/job.sh")
    first = dict(host="node", boot_id="boot", pid=100, sequence=1, realtime_lo=100_010_000_000,
                 realtime_hi=100_010_000_100, argv=args, uid=None)
    second = {**first, "sequence": 2, "pid": 101}
    other = {**first, "sequence": 3, "pid": 102, "uid": 1002}
    assert bind(snapshot, [first, other], "boot")["verdict"] == "unique"
    result = bind(snapshot, [first, other, second], "boot")
    assert result["verdict"] == "ambiguous"
    assert result["candidate_sequences"] == [1, 2]
    assert result["uid_missing_sequences"] == [1, 2]
    assert bind(snapshot, [{**first, "argv": None}], "boot")["verdict"] == "unresolved"


def test_clock_mapping_bounds_and_discontinuity():
    before = dict(boot_id="boot", boot_low=100, boot_high=110, realtime_ns=1000)
    after = dict(boot_id="boot", boot_low=200, boot_high=210, realtime_ns=1100)
    assert boot_interval(150, before, after) == (1040, 1050)
    assert boot_interval(220, before, after) is None
    assert boot_interval(150, before, {**after, "realtime_ns": 10_000_000}) is None
