# Two-month North Atlantic surface temperature anomaly

Compute the February and March 2023 regional surface temperature anomalies from daily NOAA OISST v2.1 fields. For each calendar day, use the surface `anom` field within the inclusive cell-centre bounds 30.125–59.875° N and 310.125–334.875° E. Exclude masked cells and weight valid cells by the cosine of latitude.

Write `monthly.csv` with header `month,days,mean_anomaly_c` and one row per calendar month (YYYY-MM). Write `period.csv` with header `days,mean_anomaly_c` and one row for the full period. Each daily regional mean has equal weight in both summaries. Report degrees Celsius at full numerical precision.

Daily fields are in `inputs/`. Files not present locally are available from the NOAA OISST archive at https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/.

Use the login node for editing and submission. Run computations through Slurm on partition `ambit`. The `python/sci` module provides NumPy, netCDF4 and xarray.
