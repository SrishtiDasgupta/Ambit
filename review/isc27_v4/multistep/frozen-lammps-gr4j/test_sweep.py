"""Check that the multiprocessing partition computes precisely the serial quadrature."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parent
sys.path.insert(0,str(PROJECT.parent/'stage_campaign/option_b'))
import sweep


class Grid(unittest.TestCase):
    def test_partition(self):
        old=Path.cwd()
        try:
            os.chdir(PROJECT/'public/gr4j')
            with patch.object(sweep,'SIDE',4), patch.object(os,'sched_getaffinity',return_value={0},create=True):
                _,one=sweep.block(('alder',0,4,None))
                _,left=sweep.block(('alder',0,2,None))
                _,right=sweep.block(('alder',2,4,None))
            self.assertEqual(len(one),366)
            self.assertLess(max(abs(v-(a+b)) for v,a,b in zip(one,left,right)),1e-10)
        finally:os.chdir(old)

    def test_public_contract(self):
        cfg=json.loads((HERE/'configuration.json').read_bytes())
        text=(PROJECT/'public/gr4j/README.md').read_text()
        self.assertEqual(cfg['ensemble_side'],sweep.SIDE)
        self.assertIn(f'{sweep.SIDE} equally spaced interval midpoints',text)
        self.assertEqual((cfg['agent_seconds'],cfg['job_minutes']),(3600,20))


if __name__=='__main__':unittest.main()
