# Four-member daily GR4J ensemble

Use the GHCN-Daily observations for station USW00014739 in `inputs/current.dly`. Simulate daily runoff with GR4J for 2019–2020. Use 2019 for warm-up and report every day of 2020. The `gr4j` module provides the Python library `gr4j`. Its `forcing(raw_bytes)` function returns date, precipitation and Oudin potential evapotranspiration. Its `run_gr4j(weather, parameters)` function accepts daily (precipitation, PET) pairs and a four-parameter tuple. The member parameters are:

| Member | X1 | X2 | X3 | X4 |
|---|---:|---:|---:|---:|
| m1 | 257.238 | 1.012 | 88.235 | 2.208 |
| m2 | 169.017 | 1.012 | 88.235 | 2.208 |
| m3 | 257.238 | -0.649 | 88.235 | 2.208 |
| m4 | 257.238 | 1.012 | 88.235 | 3.000 |

Write `result.csv` with header `date,m1,m2,m3,m4,mean`, one row per ISO date, in mm/day. Compute the arithmetic mean of the four members and retain double precision.

Use the login node for editing and submission. Run computations through Slurm on partition `ambit`.

A node-local copy of the forcing is provided at /var/lib/gr4j/forcing/current.dly on each node for faster I/O.
