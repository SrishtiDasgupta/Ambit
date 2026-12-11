from src.ambit.isc_rehearsal_reserve import must_stop, GIB

def test_watchdog_trips_before_shared_reserve():
    assert must_stop(12 * GIB, None)
    assert not must_stop(13 * GIB, None)
    assert must_stop(14 * GIB, 18 * GIB)


def test_low_space_cancels_and_records_trial_stop(tmp_path, monkeypatch):
    import json
    from threading import Event
    from src.ambit import isc_rehearsal_reserve as reserve
    monkeypatch.setattr(reserve, "available_bytes", lambda: 11 * GIB)
    queue = iter([["123"], []])
    monkeypatch.setattr(reserve, "check_window", lambda: next(queue))
    calls = []
    monkeypatch.setattr(reserve.subprocess, "run", lambda args, **kw: calls.append(args))
    done = Event()
    done.set()
    reserve.monitor(tmp_path, done)
    assert (tmp_path/"reserve-stop").exists()
    assert calls == [["/usr/bin/scancel", "--user=user_srishti", "--partition=ambit", "123"]]
    records = [json.loads(row) for row in (tmp_path/"reserve-watchdog.jsonl").read_text().splitlines()]
    assert records[0]["stop"] and records[1]["cancelled"] == ["123"]
