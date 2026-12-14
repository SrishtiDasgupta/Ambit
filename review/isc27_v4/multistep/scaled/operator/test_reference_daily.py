"""One real day verifies both numerical implementations ahead of the cluster run."""
from datetime import date
import os
from pathlib import Path
import tempfile
import sys
import numpy as np
from units import read_day,spatial_iqr
from reference import noaa_reference

if __name__=='__main__':
    source=Path(sys.argv[1]).resolve()
    old=Path.cwd()
    with tempfile.TemporaryDirectory() as temp:
        os.chdir(temp)
        try:
            Path('inputs').symlink_to(source)
            field,weights,regional=read_day(date(2023,2,1))
            answer=noaa_reference(source/'oisst-avhrr-v02r01.20230201.nc',[5,11])
            np.testing.assert_allclose(answer,[regional,*[spatial_iqr(field,weights,w) for w in (5,11)]],rtol=0,atol=1e-10)
            print('Regional mean and two global width diagnostics agree for 2023-02-01')
        finally:os.chdir(old)
