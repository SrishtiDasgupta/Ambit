from pathlib import Path
import zipfile
import sys
import subprocess

sys.path.insert(0,str(Path(__file__).parent))
from bundle import build


def test_bundle_contains_frozen_entry_and_current_adapter(tmp_path):
    target = tmp_path/'controller.pyz'
    build(target)
    with zipfile.ZipFile(target) as package:
        assert 'src/ambit/schemas/process_sensor_calibration_campaign.py' in package.namelist()
        assert 'placement.py' in package.namelist()
        assert 'entry.py' in package.namelist()
        assert 'src/ambit/isc_campaign_call_witness.py' in package.namelist()
        assert not any(name.endswith(('reference.json','.sbatch')) for name in package.namelist())
    subprocess.run([sys.executable,'-IB','-c',
                    'import sys; sys.path.insert(0,sys.argv[1]); from entry import main',
                    str(target)], cwd=tmp_path, check=True)


def test_preserved_slot_checks_inputs_and_refuses_a_second_claim(tmp_path, monkeypatch):
    import hashlib
    import importlib.util
    import json
    import pytest
    campaign = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(campaign/'option_b'))
    spec = importlib.util.spec_from_file_location('slot_prepare', campaign/'readiness_round1/prepare.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ('ROOT', 'STORE', 'PUBLIC'):
        directory=tmp_path/name
        directory.mkdir()
        monkeypatch.setattr(module, name, directory)
    slot = 'h-v4-noaa-01'
    (module.ROOT/'schedule.json').write_text(json.dumps({'slots': {slot: {'workflow':'noaa','cohort':'plain'}}}))
    project = module.PUBLIC/slot/'project'
    (project/'inputs').mkdir(parents=True)
    (project/'README.md').write_bytes(b'task')
    data = project/'inputs'/'input.nc'
    data.write_bytes(b'data')
    digest=lambda b:hashlib.sha256(b).hexdigest()
    fixture = dict(flow='noaa',cohort='plain',project=str(project),inputs={'input.nc':digest(b'data')},readme=digest(b'task'))
    trial=module.STORE/slot
    trial.mkdir()
    (trial/'project.json').write_text(json.dumps(fixture))
    assert module.stage(slot,'') == fixture
    data.write_bytes(b'drift')
    with pytest.raises(ValueError,match='differs'):
        module.stage(slot,'')
    (trial/'dispatch-claimed').mkdir()
    with pytest.raises(ValueError,match='already attempted'):
        module.stage(slot,'')
