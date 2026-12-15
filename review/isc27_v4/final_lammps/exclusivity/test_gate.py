import os
import subprocess
import sys
from pathlib import Path
from threading import Thread

def test_owner_allows_protocol_and_refuses_other_entrypoints(tmp_path):
    import gate
    result=[]
    read_fd,write_fd=os.pipe()
    import threading
    gate_started=threading.Event()
    release=threading.Event()
    def owner():
        with gate.reserve(tmp_path,'trial') as token:
            result.append(token)
            gate_started.set()
            release.wait(5)
    t=Thread(target=owner);t.start()
    try:
        assert gate_started.wait(3)
        with gate.enter(tmp_path,result[0]): pass
        for action in ('test','control','suite'):
            import pytest
            with pytest.raises(RuntimeError):
                with gate.enter(tmp_path,''): pass
            with pytest.raises(RuntimeError):
                with gate.reserve(tmp_path,action): pass
    finally:
        release.set();t.join();os.close(read_fd);os.close(write_fd)
    with gate.enter(tmp_path,''): pass


def test_incomplete_boundary_refuses_another_round(tmp_path):
    import pytest
    import gate
    (tmp_path/'recovery-required').touch()
    with pytest.raises(RuntimeError, match='operator recovery'):
        with gate.reserve(tmp_path,'later-trial'):
            pass
    with pytest.raises(RuntimeError, match='operator recovery'):
        with gate.enter(tmp_path,''):
            pass
