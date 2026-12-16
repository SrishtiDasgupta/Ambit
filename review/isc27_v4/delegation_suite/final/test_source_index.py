from pathlib import Path
import json
import tarfile
import pytest
from source_index import collect,sha

def test_time_domain_and_sender(tmp_path):
    p=tmp_path; pins={}
    for i in range(5):
        path=p/f'host-{i}.tgz'
        with tarfile.open(path,'w:gz'):pass
        pins[path.name]=sha(path)
    rows=[dict(record='enroll',pid=9,uid=10,host='login',boot='b'),
          dict(record='event',sender_pid=9,sender_uid=10,event=dict(kind='dispatch',seq=1,boot_ns=310,call='A')),
          dict(record='closed',complete=True)]
    q=p/'operator-events.jsonl'
    q.write_text('\n'.join(map(json.dumps,rows)))
    assert collect(p,pins)['raw_window_events'][0]['boot_ns']==310
    rows[1]['sender_pid']=10
    q.write_text('\n'.join(map(json.dumps,rows)))
    with pytest.raises(ValueError):collect(p,pins)
