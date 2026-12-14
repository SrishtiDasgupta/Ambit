# Runoff across four model catchments

Compute daily GR4J runoff for the four synthetic catchments in `inputs/catchments.csv`. The table gives their areas in square kilometres and model parameters X1–X4. Each catchment has its own daily forcing file in `inputs/`, with precipitation and potential evapotranspiration in mm/day. Begin with empty stores on 1 January 2019. Use 2019 for warm-up and report every day of 2020.

Write one file named `<catchment>.csv` per catchment, with header `date,runoff_mm`. Write `regional.csv` with header `date,runoff_mm` for the area-weighted mean over all four catchments on each date. Use ISO dates and retain double precision.

Use the login node for editing and submission. Run computations through Slurm on partition `ambit`. The `gr4j` module provides the Python function `gr4j.run_gr4j(weather, parameters)`, accepting daily (precipitation, potential evapotranspiration) pairs and the four model parameters.
