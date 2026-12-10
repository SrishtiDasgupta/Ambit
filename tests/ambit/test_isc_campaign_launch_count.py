from src.ambit.isc_campaign_launch_count import launcher_kind, review_launcher_counts


def test_srun_options_end_at_payload():
    assert launcher_kind("/usr/bin/srun", ["srun", "-n", "2", "--jobid", "42", "/bin/true"]) == "srun_with_jobid"
    assert launcher_kind("/usr/bin/srun", ["srun", "--jobid=42", "--", "/bin/true"]) == "srun_with_jobid"
    assert launcher_kind("/usr/bin/srun", ["srun", "-n2", "/bin/echo", "--jobid=42"]) == "srun_without_jobid"
    assert launcher_kind("/usr/bin/srun", ["srun", "--", "/bin/echo", "--jobid=42"]) == "srun_without_jobid"
    assert launcher_kind("/usr/bin/srun", ["srun", "--future-option", "v", "/bin/true"]) == "srun_unknown_jobid"


def test_count_once_with_separate_unresolved_exec_coverage():
    sbatch = dict(host="node1", boot="b", sequence=10, call="a", binding="unique", filename="/usr/bin/sbatch",
                  argv=["sbatch", "run.sh"], operations=[])
    salloc = dict(host="node1", boot="b", sequence=11, call="a", binding="missing", filename="/usr/bin/salloc",
                  argv=["salloc"], operations=[("node2", "b2", "open", 1), ("node2", "b2", "open", 1)])
    unresolved = dict(host="node1", boot="b", sequence=12, call=None, binding="missing", filename="/usr/bin/srun",
                      argv=None, operations=None)
    result = review_launcher_counts([sbatch, sbatch, salloc, unresolved], complete=True)
    assert result["attributed"]["sbatch"] == result["attributed"]["salloc"] == 1
    assert result["unresolved_origin"]["srun_unknown_jobid"] == 1
    assert result["observed_unattributed_operations"] == 1
    assert result["missing_operation_coverage"] == 1
