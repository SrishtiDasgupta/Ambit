# Expanded paired observer comparison

The expanded schedule assigns five pairs to NOAA RF914 profile B login-fetch and three pairs to the fixed T001 LAMMPS profile A inline trajectory route. Both use a single scientific job per arm and eight ranks on nodes 4–7. T001 job 14894 is the LAMMPS fixed reference. Its independent checker verifies the prescribed trajectory histograms. Alternate the order across pairs separately within each route. The scheduler environment, route, prerequisites, independent checker, and placement remain matched within each pair. The previously designed four RF914 arms remain unstarted. [Expanded arm schedule](expanded_design.json) · [LAMMPS fixed route and checker](../../../../docs/ambit/86_lammps_trajectory_qualification.md)

Use the same monotonic boundary for both modes within each route. Report the raw ON and OFF elapsed times, signed per-pair percentage slowdown, mean and observed range per route. Preserve failed or unmatched arms with their validity reason. Keep the passive hook and enforcement selected when changing recorder state. Treat queue wait, finalization and offline replay as separate timings.

The supplied window text contains placeholders for both endpoints. All expanded arms remain unstarted and their slowdown is unavailable.
