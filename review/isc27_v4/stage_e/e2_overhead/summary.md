# Stage E application overhead

DEFAULT uses the shared 128 MiB filesystem ring and elevated collector priority. FULL also observes network transfers. Each percentage compares one arm with its assigned adjacent OFF run. The table reports median slowdown and the inclusive interquartile range across scientifically passing pairs.

| Route | Profile | Paired n | Application %, median [Q1, Q3] | Total %, median [Q1, Q3] |
|---|---|---:|---|---|
| NOAA | DEFAULT | 6 | 7.560 [6.691, 9.519] | 7.399 [6.617, 9.356] |
| NOAA | FULL | 6 | 4.769 [1.986, 5.261] | 4.745 [2.007, 5.114] |
| LAMMPS | DEFAULT | 6 | 3.349 [1.492, 4.071] | 3.382 [1.223, 3.872] |
| LAMMPS | FULL | 6 | 7.543 [4.445, 8.390] | 7.495 [4.141, 8.324] |
| GR4J | DEFAULT | 6 | 2.444 [-3.189, 8.049] | 2.405 [-3.595, 7.758] |
| GR4J | FULL | 6 | 3.281 [-0.455, 7.844] | 3.295 [-0.673, 7.904] |

## Prediction and measurement

Application slowdown uses the scientific body. Total time runs from preparation to terminal scheduler accounting. The foreground Slurm step time is also available for each run. Host steal covers the observer samples bracketing the dispatched arm. Per-run evidence includes the realized numeric step allocation, Nova hostIds, worker witnesses, release identity, source loss and question applicability.

- NOAA DEFAULT predicted 0.0026 s added, measured 17.6681 s median paired difference.
- NOAA FULL predicted 0.0030 s added, measured 11.2188 s median paired difference.
- LAMMPS DEFAULT predicted 0.3353 s added, measured 7.0070 s median paired difference.
- LAMMPS FULL predicted 8.1358 s added, measured 15.1760 s median paired difference.
- GR4J DEFAULT predicted 0.0026 s added, measured 5.8967 s median paired difference.
- GR4J FULL predicted 0.0031 s added, measured 7.8290 s median paired difference.

Failed scientific checks (0). None recorded.

Phases outside 180–300 s (0). None recorded.

Incomplete enabled channels (13). arm-noaa-03, arm-noaa-10, arm-noaa-11, arm-noaa-18, arm-noaa-22, arm-noaa-23, arm-lammps-06, arm-lammps-07, arm-lammps-11, arm-lammps-23, arm-gr4j-11, arm-gr4j-15, arm-gr4j-23

Arms with steal above 5% (0). None recorded.
