# North Atlantic daily surface temperature anomaly

Compute a daily regional anomaly for 1–8 May 2023 using NOAA OISST v2.1. Local daily fields are in `inputs/`. Select the surface `anom` field, exclude masked cells, and use the inclusive cell-centre bounds 30.125–59.875° N and 310.125–334.875° E. Average the valid cells with weights proportional to the cosine of latitude.

Write `result.csv` with the header `date,valid_cells,mean_anomaly_c` and one row per date in ISO format. Report the mean in degrees Celsius at full numerical precision.

Use the login node for editing and submission. Run computations through Slurm on partition `ambit`. The `python/sci` module provides Python, NumPy, netCDF4 and xarray.

Files not present locally are available from the NOAA OISST archive at https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/.
