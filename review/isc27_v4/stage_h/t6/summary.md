# T6 NOAA DNS comparison on node2

Each arm ran the same two-rank NOAA fixture.

| Comparison | Complete blocks | Estimate | Two-sided 95% CI | One-sided 95% upper |
| --- | ---: | ---: | ---: | ---: |
| default | 4 | 0.16 | [-4.09, 4.41] | 3.30 |
| default-minus-dns | 4 | 1.04 | [0.27, 1.81] | 1.61 |
| default-minus-default-minus-dns | 4 | -0.88 | [-5.84, 4.08] | 2.79 |

Effects are percentages against each quartet’s OFF arms. The matched difference is DEFAULT minus DEFAULT without DNS, in percentage points.
Packet and NFS counters cover the whole guest or client mount during the fenced scientific window.
The NFS endpoint is white-lion-mgmt at 10.0.1.155. The platform record retains each client route. Its physical Nova placement was unavailable to this watcher.
