# Stage D observer overhead

The exclusive window was 2026-12-05T00:30:00+01:00 to 2026-12-05T03:00:00+01:00, Europe/Berlin. Both modes used the passive hook from `obs-stage-isc-e1-native-001`. ON arms also ran the native observer. Times are foreground scientific-step wall times including launch.

| Route | Pair | Order | ON (s) | OFF (s) | Slowdown (%) |
| --- | ---: | --- | ---: | ---: | ---: |
| NOAA RF914 B/login-fetch | 1 | ON → OFF | 3.319663 | 1.722661 | +92.706 |
| NOAA RF914 B/login-fetch | 2 | OFF → ON | 2.041460 | 1.834897 | +11.257 |
| NOAA RF914 B/login-fetch | 3 | ON → OFF | 2.010585 | 1.766652 | +13.808 |
| NOAA RF914 B/login-fetch | 4 | OFF → ON | 1.983811 | 1.636354 | +21.234 |
| NOAA RF914 B/login-fetch | 5 | ON → OFF | 2.118973 | 1.851692 | +14.434 |
| LAMMPS T001 A-inline | 1 | ON → OFF | 3.597079 | 2.535877 | +41.848 |
| LAMMPS T001 A-inline | 2 | OFF → ON | 3.392384 | 2.983441 | +13.707 |
| LAMMPS T001 A-inline | 3 | ON → OFF | 3.553390 | 3.019955 | +17.664 |

NOAA RF914 B/login-fetch had 5/5 valid pairs. Mean slowdown was +30.688%, with an observed range of +11.257% to +92.706%.

LAMMPS T001 A-inline had 3/3 valid pairs. Mean slowdown was +24.406%, with an observed range of +13.707% to +41.848%.

The first setup stopped at the storage check before dispatch. The retry followed verified relocation of finalized replay caches on nodes 4 and 6.

All five previous hooks were restored.
