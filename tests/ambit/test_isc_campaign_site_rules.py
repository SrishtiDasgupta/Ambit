from errno import ECONNREFUSED, EINPROGRESS

from src.ambit.isc_campaign_v4_normalize import settle_connects
from src.ambit.isc_campaign_v4_recipes import container
from src.ambit.isc_f23_prolog import selects_job


def test_campaign_noaa_uses_ordinary_srun_and_the_published_proxy():
    argv = container(["/usr/bin/python3"], [], "D", 2, site_proxy=True)
    assert argv[0] == "/usr/bin/srun"
    assert all(f"{key}=http://127.0.0.1:18381" in argv
               for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"))
    assert not any("18380" in arg for arg in argv)


def test_name_independent_gate_excludes_existing_jobs_and_ignores_names():
    policy = {"name_independent": True, "excluded_jobs": ["16461", "16463", "16465"]}
    assert selects_job(policy, "17000", "example-delayed")
    assert selects_job(policy, "17000", "")
    assert not selects_job(policy, "16461", "acq-canary")
    assert not selects_job(policy, "17000", "array", "16465")
    assert not selects_job({"job_name_prefix": "acq-fixed-"}, "17000", "arbitrary")


def connect(ordinal, error, **changes):
    values = dict(host="worker", boot="boot", job="10", socket=[7, 1], address="127.0.0.1",
                  port=18381, transport="tcp", at=10 * ordinal, returned_at=10 * ordinal + 1,
                  operation="connect", errno=error, success=error == 0,
                  connect_status={0: "established", EINPROGRESS: "pending", ECONNREFUSED: "failed"}[error],
                  evidence={"ordinal": ordinal})
    return dict(values, **changes)


def test_pending_connect_needs_later_completion_on_the_same_socket():
    attempt = connect(1, EINPROGRESS)
    settle_connects([attempt, connect(2, 0, socket=[7, 2])])
    assert attempt["connect_status"] == "pending"
    settle_connects([attempt, connect(3, 0, port=18382)])
    assert attempt["connect_status"] == "pending"
    settle_connects([attempt, connect(4, ECONNREFUSED)])
    assert attempt["connect_status"] == "pending"
    settle_connects([attempt, connect(5, 0)])
    assert attempt["connect_status"] == "established"
    assert attempt["errno"] == EINPROGRESS
    assert attempt["completion_evidence"] == {"ordinal": 5}
