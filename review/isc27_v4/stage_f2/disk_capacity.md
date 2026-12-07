# E2b spool and archive check

Every White Lion host is listed below. The runtime spool floor is 1.00 GiB.
The E2b NFS export had 188.30 GiB free across its six capture hosts.
They share one export, so the free space is counted once.

An E2 arm volume is the native collector output bytes plus eight archive framing bytes per archived record. For each route and profile, the largest of the six E2 ON arms is multiplied by 20 measured ON arms and a 25% allowance for metadata and variation. OFF pairs and separate OFF diagnostics contribute no observer record payload. The estimate uses the earlier E2 capture scope.

DEFAULT needs a planning budget of **2.72 GiB**. A separate equally sized FULL schedule adds **139.22 GiB**.

| Route | DEFAULT GiB | Additional FULL GiB |
| --- | ---: | ---: |
| NOAA | 0.96 | 1.56 |
| LAMMPS | 0.98 | 136.29 |
| GR4J | 0.78 | 1.37 |

Spool margin is free space above the 1 GiB floor. The DEFAULT and FULL buffer columns also subtract a full host arm at 125% of the E2 maximum. This represents an entire arm accumulating locally without archive progress. Live publication drains the spool during the arm.

| Host | Local free GiB | Spool margin GiB | Paths present (spool / archive) | DEFAULT buffer margin GiB | FULL buffer margin GiB |
| --- | ---: | ---: | --- | ---: | ---: |
| white-lion-login | 1.27 | 0.27 | yes / yes | 0.23 | 0.22 |
| white-lion-mgmt | 10.22 | 9.22 | no / no | — | — |
| white-lion-node-small | 6.87 | 5.87 | no / no | — | — |
| white-lion-node1 | 6.59 | 5.59 | yes / yes | 5.58 | 3.16 |
| white-lion-node10 | 3.28 | 2.28 | yes / yes | — | — |
| white-lion-node11 | 6.04 | 5.04 | yes / yes | — | — |
| white-lion-node12 | 5.87 | 4.87 | yes / yes | — | — |
| white-lion-node13 | 4.75 | 3.75 | yes / yes | — | — |
| white-lion-node14 | 7.62 | 6.62 | yes / yes | — | — |
| white-lion-node15 | 7.81 | 6.81 | yes / yes | — | — |
| white-lion-node16 | 3.04 | 2.04 | yes / yes | — | — |
| white-lion-node2 | 7.02 | 6.02 | yes / yes | 6.01 | 4.13 |
| white-lion-node3 | 3.57 | 2.57 | yes / yes | 2.57 | 2.56 |
| white-lion-node4 | 1.77 | 0.77 | yes / yes | 0.76 | -0.48 |
| white-lion-node5 | 4.26 | 3.26 | yes / yes | 3.26 | 1.45 |
| white-lion-node6 | 3.02 | 2.02 | yes / yes | — | — |
| white-lion-node7 | 2.26 | 1.26 | yes / yes | — | — |
| white-lion-node8 | 3.16 | 2.16 | yes / yes | — | — |
| white-lion-node9 | 3.30 | 2.30 | yes / yes | — | — |

FULL depends on live archive drainage at the conservative whole-arm estimate on white-lion-node4. The recorded spool reserve still governs live capture.

Directory availability on guests outside the six planned capture hosts is recorded with their nearest existing filesystem. See the JSON for the timestamp, mount source and measured path. [Capacity receipt](disk_capacity.json)
