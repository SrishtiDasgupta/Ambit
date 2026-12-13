from src.ambit.isc_launcher_guard import generation_guard


def test_script_16877_and_extra_library():
    path = "/project/run_gr4j.sbatch"
    op = dict(ordinal=74456, object=[0,50,16807320], path=path, requested=path, flags=0)
    image = dict(filename="/usr/bin/sbatch", argv=["sbatch","run_gr4j.sbatch"],
                 script_snapshot=(path, "/project"), complete=True, host="login", boot="b",
                 earliest=100, start=80, opens=[op])
    catalog = {("login","b"): dict(host="login",boot="b",objects={},
                                   site_prefix_catalogs=[dict(identities=[],captured_boot_ns=1)])}
    def verdict(**changes):
        return generation_guard(dict(image, **changes),catalog,require_site_prefix=True,
                                strict_inputs=True)["status"]
    assert verdict() == "pass"
    extra = dict(op,ordinal=7,object=[0,50,18],path="/project/extra.so",requested="/project/extra.so")
    assert verdict(opens=[op,extra]) == "unclassified-open"
    assert verdict(argv=None) == "unclassified-open"
    assert verdict(argv=["sbatch","other.sbatch","run_gr4j.sbatch"]) == "unclassified-open"
    assert verdict(opens=[op,dict(op,ordinal=8)]) == "unclassified-open"


def test_unapproved_verified_nonlibrary_is_not_trusted():
    op = dict(ordinal=1, object=[0,50,12], path="/other/log", requested="/other/log", flags=0)
    row = dict(filename="/usr/bin/srun", opens=[op], complete=True, host="h", boot="b",
               start=8, earliest=100)
    item = dict(object=op["object"],ctime_ns=1,status="verified",kind="verified-nonlibrary")
    cat = {("h","b"): dict(host="h",boot="b",objects={"log":item},
                           site_prefix_catalogs=[dict(identities=[],captured_boot_ns=1)])}
    assert generation_guard(row,cat,require_site_prefix=True,strict_inputs=True)["status"]=="unclassified-open"


def test_srun_only_its_own_input_option_counts():
    from src.ambit.isc_launcher_guard import launcher_input
    op = dict(ordinal=5, path="/project/data", requested="/project/data", object=[1,2,3], flags=0)
    def result(argv):
        return launcher_input(dict(filename="/usr/bin/srun",argv=argv,opens=[op]))
    assert result(["srun","-n","1","--input=/project/data","app"]) == 5
    assert result(["srun","app","--input=/project/data"]) is None
