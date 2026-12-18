import unittest
from score import predict


class CommonProjection(unittest.TestCase):
    def test_conflicting_return_cannot_resolve_job_with_two_row_owners(self):
        rows=[dict(question='Q3',unit=[c],value=dict(submissions=[dict(job='1')]),evidence=['ref'])
              for c in ('A','B')]
        op=dict(host='white-lion-node1',capture_job='1',operation='open',host_path='/data/h.dat',
                write=True,success=True,evidence='ref')
        result=predict('V4',dict(rows=rows,jobs=[]),[op],{}, {'1':'B'},'/shared/h.dat')
        self.assertIsNone(result[0][0])

    def test_dependency_can_find_writer_by_handle_after_rename(self):
        ops=[
            dict(host='white-lion-node1',capture_job='1',operation='open',requested_path='/data/tmp',
                 write=True,success=True,call='A',tree=True,attribution='unique',evidence={'ordinal':1}),
            dict(host='white-lion-node2',capture_job='2',operation='open',requested_path='/shared/h.dat',
                 read=True,success=True,call='B',tree=True,attribution='unique',evidence={'ordinal':2})]
        ids={(o['host'],o['capture_job'],o['evidence']['ordinal']):('handle','sidecar') for o in ops}
        data=dict(rows=[],jobs=[dict(job='1',end='01'),dict(job='2',start='02')])
        self.assertEqual(predict('AMBIT',data,ops,ids,{},'/shared/h.dat')[4][0],['A','B'])
