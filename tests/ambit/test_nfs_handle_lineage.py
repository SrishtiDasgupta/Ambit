from src.ambit.isc_campaign_file_lineage import file_lineage
from .test_isc_campaign_file_lineage import opened, call


def test_strict_lineage_requires_open_identity_and_refuses_a_replacement():
    calls = {"A": call(1, 2), "B": call(3, 4)}
    jobs = {"10": {"end": "1", "evidence": ["end"]}, "11": {"submit": "2", "evidence": ["submit"]}}
    path = "/shared/checkpoint"
    w = opened(job="10", call="A", write=True, mutation=True, returned_at=5,
               resolved_host_path=path, shared_path=True)
    r = opened(job="11", call="B", read=True, at=1, host="node3", resolved_host_path=path, shared_path=True)
    def pair(writer, reader):
        return file_lineage([writer, reader], calls, jobs, require_identity=True)
    assert pair(w, r)[0]["reason"] == "Shared path without verified object identity"
    key = ("10.0.0.1", "/export", 36, "a"*64)
    w.update(nfs_identity=key, nfs_evidence=[{"sidecar": 1}])
    r.update(nfs_identity=key, nfs_evidence=[{"sidecar": 2}])
    verified, = pair(w, dict(r, path="/another/name", resolved_host_path="/another/name"))
    assert verified["reason"] is None
    assert {"sidecar": 2} in verified["evidence"]
    assert pair(w, dict(r, nfs_identity=(*key[:3], "b"*64))) == []
    assert pair(w, dict(r, nfs_identity=("10.0.0.2", *key[1:])))[0]["reason"]


def test_sidecar_requires_unique_open_and_pinned_superblock():
    import json
    from types import SimpleNamespace
    import pytest
    from src.ambit.nfs_open_identity import DOMAIN, POLICY, RECORD, SIDECAR, open_identities
    domain=dict(host="node3",boot="b",schema=POLICY,server="10.0.0.1",port=2049,
                export="/share",fsid="ab:ef",namespace=10,mount=12,device=[0,50])
    members={"capture-profile.json":json.dumps({POLICY:"/share"}).encode(),
             "capture-binding.json":b'{"boot_id":"b"}',DOMAIN:json.dumps(domain).encode()}
    replay=SimpleNamespace(members=members,host="node3",evidence=lambda name,**kw:dict(member=name,**kw))
    # A bind mount inside a container uses independent mount/namespace IDs.
    row=SimpleNamespace(object_enriched=True,mount_namespace_inode=90,mount_id=91,
                        device_major=0,device_minor=50,inode=100,pid=8,entry_boot_ns=111,result=4)
    native=[(7,row)]
    frame=RECORD.pack(111,0,50,100,90,91,8,1,36,b"a"*32)
    members[SIDECAR]=frame
    assert open_identities(replay,native)[7][0]==("10.0.0.1",2049,"ab:ef",36,(b"a"*32).hex())
    for bad in (b"",frame[:-1],frame+frame,RECORD.pack(111,0,50,100,8,91,8,1,36,b"a"*32)):
        members[SIDECAR]=bad
        with pytest.raises(ValueError):
            open_identities(replay,native)
    members[SIDECAR]=RECORD.pack(111,0,50,100,90,91,8,2,0,bytes(32))
    assert open_identities(replay,native)=={}
    members["capture-profile.json"]=b"{}"
    with pytest.raises(ValueError):
        open_identities(replay,native)
    del members[DOMAIN],members[SIDECAR]
    assert open_identities(replay,native)=={}
