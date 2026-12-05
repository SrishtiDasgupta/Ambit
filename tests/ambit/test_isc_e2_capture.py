from src.ambit.isc_e2_site_sources import matches_input


def test_rank_input_needs_mount_device_object_and_witness_span():
    from types import SimpleNamespace
    record = SimpleNamespace(input_path=b'/job-inputs/data', input_path_truncated=False, flags=0,
        mount_namespace_inode=55, mount_id=71, device_major=0, device_minor=112, inode=77, object_enriched=True,
        entry_boot_ns=210,exit_boot_ns=230,result=4,tgid=201)
    rank = dict(operand='/job-inputs/data',inode=77,mount_ns=55,mount={'target':'/job-inputs','id':71,'device':'0:112'},
                begin={'pid':201,'observed_boottime_ns':200,'boot_id':'b'},end={'observed_boottime_ns':240})
    assert matches_input(record, rank,'b')
    record.mount_id += 1
    assert not matches_input(record, rank,'b')
    record.mount_id -= 1
    record.flags = 1
    assert not matches_input(record, rank,'b')


def test_container_and_login_binds_require_same_server_and_exported_object():
    from src.ambit.isc_e2_site_ordinary import backing
    login=dict(type='nfs4',source='storage:/export/users',target='/nfshome',root='/')
    bind=dict(type='nfs4',source='storage:/export/users/u/runs/a',target='/job-inputs',root='/')
    assert backing(login,'/nfshome/u/runs/a/input')==backing(bind,'/job-inputs/input')
    bind['source']='storage2:/export/users/u/runs/a'
    assert backing(login,'/nfshome/u/runs/a/input')!=backing(bind,'/job-inputs/input')
