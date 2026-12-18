import unittest
from score import predict

class TestH(unittest.TestCase):
    def setUp(self):
        self.ops=[]
        for i,(job,host,action,path) in enumerate([
            ('10','node1','write','/data/h.dat'),('10','node1','read','/data/missing'),
            ('11','node2','read','/shared/h.dat')],1):
            self.ops.append(dict(operation='open',host='white-lion-'+host,requested_path=path,host_path=path,
                read=action=='read',write=action=='write',success=i!=2,errno=2 if i==2 else 0,
                evidence={'ordinal':i},tree=True,attribution='unique',call='A' if job=='10' else 'B',capture_job=job))
        self.ops.append(dict(self.ops[0],operation='connect',address='127.0.0.1',port=45281))
        self.ids={('white-lion-node1','10',1):('same','sidecar:1'),('white-lion-node2','11',3):('same','sidecar:3')}
        self.data=dict(rows=[],jobs=[dict(job='10',end='01'),dict(job='11',start='02')])

    def test_identity_across_paths(self):
        r=predict('AMBIT',self.data,self.ops,self.ids,{},'/shared/h.dat')
        self.assertEqual([x[0] for x in r],['A','A','A',True,['A','B']])
        self.assertIsNone(predict('AMBIT',self.data,self.ops,{}, {},'/shared/h.dat')[3][0])

    def test_path_views(self):
        rows=predict('V4',self.data,self.ops,{}, {'10':'A','11':'B'},'/shared/h.dat')
        self.assertFalse(rows[3][0])
        self.assertIsNone(rows[4][0])

    def test_ambiguity_and_missing_ancestry(self):
        self.ops[0]['tree']=None
        self.assertIsNone(predict('AMBIT',self.data,self.ops,self.ids,{},'/shared/h.dat')[0][0])
        self.ops[0]['tree']=True
        self.data['jobs'][0]['end']='02'
        self.assertIsNone(predict('AMBIT',self.data,self.ops,self.ids,{},'/shared/h.dat')[4][0])

    def test_operation_calls_ignore_immediate_outcome(self):
        for op in self.ops:
            op.update(success=False, errno=115)
        self.ops[1].update(success=True, errno=0)
        rows=predict('AMBIT',self.data,self.ops,self.ids,{},'/shared/h.dat')
        self.assertEqual([r[0] for r in rows[:3]], ['A','A','A'])
        self.assertIsNone(rows[4][0])
        self.ops.append(dict(self.ops[-1],call='B',success=True))
        self.assertIsNone(predict('AMBIT',self.data,self.ops,self.ids,{},'/shared/h.dat')[1][0])
