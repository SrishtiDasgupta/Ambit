import unittest
from sweep import NS,active,guess,windows


class Windows(unittest.TestCase):
    def setUp(self):
        self.calls={k:dict(dispatch_ns=s*NS,returned_ns=e*NS,host='login',boot='b')
                    for k,s,e in [('A',1,3),('B',6,7)]}

    def op(self,s,name=''):
        return dict(operation='exec',host='login',boot='b',at=s*NS,filename=name)

    def test_extensions_do_not_cross_host_boot_or_next_dispatch(self):
        self.assertEqual(active(windows(self.calls,1),self.op(6)),['A','B'])
        self.assertEqual(active(windows(self.calls,3),self.op(6)),['B'])
        self.assertFalse(active(windows(self.calls,2),dict(self.op(6),boot='other')))

    def test_best_guess(self):
        ops=[self.op(2,'/usr/bin/sbatch'),self.op(6,'/usr/bin/srun')]
        job=dict(submit='1970-01-01T00:00:09')
        self.assertEqual(guess(job,dict(operations=ops),windows(self.calls,0),(0,0)),'B')
        self.assertEqual(guess(job,dict(operations=[]),windows(self.calls,0),(0,0)),'B')
