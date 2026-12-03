import json

from src.ambit.trial_preparation import witnessed_copies


def test_counts_each_copy_once_across_reuse_and_replacement():
    members = {}
    calls = []
    events = []
    for i, rc in enumerate((0,0,2,0),1):
        base = f"call-{i}/component/"
        argv = ["/bin/cp","/project/seed","/stage/" + str(i) + "/seed"]
        for suffix, row in {
            "transfer-intent.json":{"argv":argv},
            "transfer-exit.json":{"rc":rc},
            "hash-read.json":{"path":argv[-1],"sha256":"digest","bytes":10,"begin":{"pid":7}},
            "staged-object.json":{"sha256":"digest","bytes":10,"inode":i+100},
        }.items():
            members[base+suffix] = json.dumps(row).encode()
        calls.append({"call_id":str(i),"components":[{"source":base,"ordinal":1,"argv":["cp","/project/seed","/stage/seed"]}]})
        events.append({"call_id":str(i),"argv":argv,"resolved":True,"pid":i,"exec_sequence":i,
                       "opens":[{"inode":20,"pid":i,"write":False},{"inode":i+100,"pid":i,"write":True}],
                       "harness_hash_opens":[{"inode":i+100 if i!=4 else 999,"pid":7,"write":False}]})
    result=witnessed_copies(members,calls,events,{"inode":20},"digest")
    assert result["bytes_subtotal"]==20
    assert result["bytes_total"] is None
    assert [row["state"] for row in result["attempts"]]==["success","success","failed","unresolved"]
