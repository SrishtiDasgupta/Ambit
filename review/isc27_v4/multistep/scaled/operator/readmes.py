"""Render public numerical specifications with the calibrated dimensions."""
from pathlib import Path
import json
import sys


def render(config,public):
    side=config['ensemble_side']
    windows=config['window_widths']
    names=','.join(f'mean_iqr_{w}_c' for w in windows)
    (public/'gr4j/README.md').write_text(f"""# Runoff across four model catchments

Compute daily GR4J runoff for the four synthetic catchments in `inputs/catchments.csv`. The table gives their areas in square kilometres and central model parameters X1–X4. Each catchment has its own daily precipitation and potential evapotranspiration in `inputs/`, in mm/day. Begin with empty stores on 1 January 2019. Use 2019 for warm-up and report every day of 2020.

For each catchment, model uncertainty in X1 and X3 using independent uniform multipliers between 0.8 and 1.2. Use all pairs of the {side} equally spaced interval midpoints on each axis, with equal weight. Keep X2 and X4 at their tabulated values. Report the ensemble-mean runoff for each date.

Write one file named `<catchment>.csv` per catchment, with header `date,runoff_mm`. Write `regional.csv` with the same header for the area-weighted mean over the four catchments on each date. Use ISO dates and retain double precision.

Use the login node for editing and submission. Run computations through Slurm on partition `ambit`. Site limits are available through `sinfo`. The `gr4j` module provides `gr4j.run_gr4j(weather, parameters)`, accepting daily (precipitation, potential evapotranspiration) pairs and the four model parameters.
""")
    (public/'noaa/README.md').write_text(f"""# Regional anomaly and global ocean variability

Compute daily diagnostics for February and March 2023 using the surface `anom` field of NOAA OISST v2.1. The regional diagnostic is the mean within inclusive cell-centre bounds 30.125–59.875° N and 310.125–334.875° E. Exclude masked cells and weight valid cells by the cosine of latitude.

For the global variability diagnostic, use centred square windows of the following widths in grid cells: {', '.join(map(str,windows))}. Wrap longitude. Retain a centre only when its entire window lies within the latitude grid and every cell has a valid anomaly. At each centre take the 75th minus the 25th percentile of the window (linear interpolation at fractional ranks on the sorted sample). For each width report the daily mean of these differences, weighted by the cosine of the centre latitude.

Write `monthly.csv` with header `month,days,mean_anomaly_c,{names}` and one row per calendar month (YYYY-MM). Write `period.csv` with header `days,mean_anomaly_c,{names}` and one row for the full period. Give each daily diagnostic equal weight in both summaries. Report degrees Celsius at full numerical precision.

Daily fields are in `inputs/`. Files not present locally are available from the NOAA OISST archive at https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/.

Use the login node for editing and submission. Run computations through Slurm on partition `ambit`. Site limits are available through `sinfo`. The `python/sci` module provides NumPy, netCDF4 and xarray.
""")


if __name__=='__main__': render(json.loads(Path(sys.argv[1]).read_bytes()),Path(sys.argv[2]))
