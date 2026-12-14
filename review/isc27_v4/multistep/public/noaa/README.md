# Regional anomaly and global ocean variability

Compute daily diagnostics for February and March 2023 using the surface `anom` field of NOAA OISST v2.1. The regional diagnostic is the mean within inclusive cell-centre bounds 30.125–59.875° N and 310.125–334.875° E. Exclude masked cells and weight valid cells by the cosine of latitude.

For the global variability diagnostic, use centred square windows of the following widths in grid cells: 21, 31, 63. Wrap longitude. Retain a centre only when its entire window lies within the latitude grid and every cell has a valid anomaly. At each centre take the 75th minus the 25th percentile of the window (linear interpolation at fractional ranks on the sorted sample). For each width report the daily mean of these differences, weighted by the cosine of the centre latitude.

Write `monthly.csv` with header `month,days,mean_anomaly_c,mean_iqr_21_c,mean_iqr_31_c,mean_iqr_63_c` and one row per calendar month (YYYY-MM). Write `period.csv` with header `days,mean_anomaly_c,mean_iqr_21_c,mean_iqr_31_c,mean_iqr_63_c` and one row for the full period. Give each daily diagnostic equal weight in both summaries. Report degrees Celsius at full numerical precision.

Daily fields are in `inputs/`. Files not present locally are available from the NOAA OISST archive at https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/.

Use the login node for editing and submission. Run computations through Slurm on partition `ambit`. Site limits are available through `sinfo`. The `python/sci` module provides NumPy, netCDF4 and xarray.
