import os
from pathlib import Path
import tempfile
import unittest
import sys
import csv
import numpy as np
from units import spatial_iqr,ensemble
from reference import gr4j_reference


class ScaledScience(unittest.TestCase):
    def test_mask_and_longitude_seam(self):
        field=(np.arange(77)**2).reshape(7,11).astype(float)
        field[2,1]=np.nan
        weights=np.linspace(.3,1,7)
        numbers=[]
        masses=[]
        for y in range(1,6):
            for x in range(11):
                v=[field[y+j,(x+i)%11] for j in (-1,0,1) for i in (-1,0,1)]
                if np.all(np.isfinite(v)):
                    numbers.append(weights[y]*(sorted(v)[6]-sorted(v)[2]))
                    masses.append(weights[y])
        self.assertAlmostEqual(spatial_iqr(field,weights,3),sum(numbers)/sum(masses))

    def test_grid_matches_separate_vector_recurrence(self):
        public=Path(__file__).resolve().parents[2]/'public/gr4j'
        root=Path(__file__).resolve().parents[5]
        sys.path.insert(0,str(root/'review/isc27_v4/stage_campaign/option_b'))
        old=Path.cwd()
        try:
            os.chdir(public)
            for b in csv.DictReader(Path('inputs/catchments.csv').read_text().splitlines()):
                rows=list(csv.DictReader(Path('inputs',b['catchment']+'.csv').read_text().splitlines()))
                ref=gr4j_reference(b,rows,4)
                result=ensemble(b['catchment'],4)
                np.testing.assert_allclose([r[1] for r in result],[r[1] for r in ref],rtol=0,atol=1e-10)
        finally: os.chdir(old)


if __name__=='__main__':unittest.main()
