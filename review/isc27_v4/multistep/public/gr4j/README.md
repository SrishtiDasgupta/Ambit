# Runoff across four model catchments

Compute daily GR4J runoff for the four synthetic catchments in `inputs/catchments.csv`. The table gives their areas in square kilometres and central model parameters X1–X4. Each catchment has its own daily precipitation and potential evapotranspiration in `inputs/`, in mm/day. Begin with empty stores on 1 January 2019. Use 2019 for warm-up and report every day of 2020.

For each catchment, model uncertainty in X1 and X3 using independent uniform multipliers between 0.8 and 1.2. Use all pairs of the 500 equally spaced interval midpoints on each axis, with equal weight. Keep X2 and X4 at their tabulated values. Report the ensemble-mean runoff for each date.

Write one file named `<catchment>.csv` per catchment, with header `date,runoff_mm`. Write `regional.csv` with the same header for the area-weighted mean over the four catchments on each date. Use ISO dates and retain double precision.

Use the login node for editing and submission. Run computations through Slurm on partition `ambit`. Site limits are available through `sinfo`. The `gr4j` module provides `gr4j.run_gr4j(weather, parameters)`, accepting daily (precipitation, potential evapotranspiration) pairs and the four model parameters.
