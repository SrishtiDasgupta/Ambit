"""Login qualification with an ephemeral credential and an operator-side echo fixture."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import secrets
import socket
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from isc_campaign_call_witness import BoundaryReceiver, RUNTIME, STORE
from isc_campaign_pinned_plugin import PLUGIN, install_discovery, verify_hooks
from isc_campaign_provider_proxy import ProviderProxy, exchange


def client(path, keyfile):
    sys.path.insert(0, str(RUNTIME.parent.parent.parent))
    # Only plugin registration is exercised, with an inert campaign hook consumer.
    import types
    for name in ('src', 'src.ambit', 'src.ambit.isc_campaign_shell_agent'):
        sys.modules[name] = types.ModuleType(name)
    os.environ['HERMES_HOME'] = tempfile.mkdtemp()
    from hermes_cli.plugins import PluginManager
    home = Path(os.environ['HERMES_HOME'])
    (home/'config.yaml').write_text('plugins:\n  enabled: [ambit-campaign-receipt]\n  isolation: in_process\n')
    conflict = home/'plugins/ambit-campaign-receipt'
    conflict.mkdir(parents=True)
    (conflict/'plugin.yaml').write_bytes((PLUGIN/'plugin.yaml').read_bytes())
    install_discovery()
    verify_hooks()
    manifests = PluginManager()._collect_directory_manifests()
    assert [Path(m.path) for m in manifests] == [PLUGIN]
    assert not any(os.access(p, os.W_OK) for p in (PLUGIN, *PLUGIN.parents, *PLUGIN.iterdir()))
    try:
        fd = os.open(PLUGIN / '__init__.py', os.O_WRONLY)
    except PermissionError:
        pass
    else:
        os.close(fd)
        raise AssertionError('Plugin writable')
    try:
        Path(keyfile).read_bytes()
    except PermissionError:
        pass
    else:
        raise AssertionError('Credential readable')
    # The child has the same UID and knows the socket path.
    subprocess.run(['/bin/sh', '-c', 'exec "$1" -IB "$2" denied "$3"', 'sh',
                    str(RUNTIME), str(Path(__file__)), path], check=True)
    assert exchange(path, b'{"control":true}') == (200, 'application/json', b'{"ok":true}')
    import shutil
    shutil.rmtree(home)
    print('Four hooks loaded from the pinned plugin. Pinned plugin selected, file open for write denied, ancestors unwritable, credential read denied, enrolled request succeeded.', flush=True)


def control():
    from time import time_ns
    acct = pwd.getpwnam('user_srishti')
    trial = 'proxy-control-' + str(time_ns())
    receiver = BoundaryReceiver(STORE / trial, trial, acct.pw_uid)
    with tempfile.TemporaryDirectory(dir='/run/ambit-provider') as work:
        keyfile = Path(work) / 'control.key'
        keyfile.write_text(secrets.token_hex(32))
        keyfile.chmod(0o400)
        expected = hashlib.sha256(keyfile.read_bytes()).digest()
        received = []
        def check(body, key):
            assert hashlib.sha256(key.encode()).digest() == expected
            assert body == b'{"control":true}'
            received.append(True)
            return 200, 'application/json', b'{"ok":true}'
        proxy = ProviderProxy(receiver, credential=keyfile, upstream=check)
        try:
            proc = subprocess.Popen([str(RUNTIME), '-IB', str(Path(__file__)), 'client', str(proxy.path), str(keyfile)],
                                    user=acct.pw_uid, group=acct.pw_gid, extra_groups=os.getgrouplist(acct.pw_name,acct.pw_gid),
                                    env={'HOME':acct.pw_dir,'PATH':'/usr/bin:/bin','HF_HUB_OFFLINE':'1'})
            try:
                receiver.enroll(proc.pid)
                proxy.start()
                assert proc.wait(timeout=90) == 0
                assert received == [True]
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        finally:
            proxy.close()
            receiver.close(proc.returncode)
    print('Exactly one request reached the operator upstream fixture. No production key or model request used.')


if __name__ == '__main__':
    if sys.argv[1] == 'client':
        client(*sys.argv[2:])
    elif sys.argv[1] == 'denied':
        try:
            exchange(sys.argv[2], b'{}')
        except (ConnectionError, EOFError):
            print('Same-UID child request rejected.', flush=True)
        else:
            raise AssertionError('Unenrolled process admitted')
    else:
        control()
