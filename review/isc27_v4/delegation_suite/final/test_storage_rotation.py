from storage_rotation import closed, release_for
import json

def test_select_only_closed_own_release(tmp_path):
    stage=tmp_path/'isc-campaign-shell-f23e2e123'
    stage.mkdir()
    host='white-lion-node4'
    assert not closed(stage,host)
    (stage/'qualification-evidence.tar.gz').write_bytes(b'sealed')
    (stage/'qualification.json').write_text(json.dumps(dict(host=host,restored_idle_hook=True)))
    assert closed(stage,host,uid=stage.stat().st_uid)
    assert not closed(stage,'white-lion-node1',uid=stage.stat().st_uid)
    rel=tmp_path/('a'*64)
    rel.mkdir()
    (stage/'staged.json').write_text(json.dumps({'releases':{'128-shared-default':rel.name}}))
    def profile(spool):
        (rel/'release.json').write_text(json.dumps(dict(release_id=rel.name,capture_profile={'storage':{'spool':spool}})))
    profile('/var/lib/ambit/other')
    assert release_for(stage,tmp_path,'') is None
    profile('/var/lib/ambit/'+stage.name)
    assert release_for(stage,tmp_path,str(rel)+'/observer.so') is None
    assert release_for(stage,tmp_path,'')==rel
