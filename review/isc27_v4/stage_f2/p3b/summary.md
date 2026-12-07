# P3b micro-benchmarks

Times are in nanoseconds per operation. Each cell gives median (IQR) across arm medians.
The paired deltas in the JSON use the adjacent OFF reference.
Outside-scope qualification uses zero native operational records in every enabled channel. The archive still retains process and exec context and health records.

| Host | Operation | OFF | DEFAULT in scope | DEFAULT outside scope | FULL in scope |
| --- | --- | ---: | ---: | ---: | ---: |
| white-lion-node1 | existing_open_close | 1482.5 (361.8) | 3788.0 (346.8) | 1939.0 (14.5) | 3735.5 (80.2) |
| white-lion-node1 | file_read | 455.5 (144.8) | 552.5 (6.5) | 548.5 (12.8) | 1172.0 (5.8) |
| white-lion-node1 | file_write | 616.0 (197.2) | 726.5 (3.2) | 726.5 (5.5) | 1347.5 (5.2) |
| white-lion-node1 | fork_exec_wait | 312995.5 (5339.2) | 355867.0 (4107.5) | 330009.0 (3180.0) | 355731.5 (4429.2) |
| white-lion-node1 | missing_open | 960.0 (234.5) | 2220.0 (139.2) | 1264.5 (8.5) | 2216.0 (145.8) |
| white-lion-node1 | pipe_read | 391.5 (93.5) | 479.0 (9.0) | 481.5 (3.2) | 1096.0 (12.8) |
| white-lion-node1 | pipe_write | 427.0 (141.2) | 526.5 (2.5) | 534.0 (2.8) | 1146.0 (19.0) |
| white-lion-node1 | tcp_connect | 13179.0 (4216.8) | 24499.5 (1878.0) | 13886.5 (50.5) | 26126.0 (2062.2) |
| white-lion-node1 | tcp_recv | 3358.0 (1091.8) | 3673.5 (22.0) | 3466.5 (10.8) | 11471.5 (4465.0) |
| white-lion-node1 | tcp_send | 3153.5 (1022.0) | 3739.5 (34.0) | 3391.0 (14.8) | 11550.5 (1945.2) |
| white-lion-node1 | udp_recvfrom | 734.5 (225.2) | 836.0 (16.5) | 870.5 (50.0) | 2340.0 (911.5) |
| white-lion-node1 | udp_sendto | 2902.5 (941.5) | 3481.0 (22.8) | 3154.0 (36.2) | 11467.5 (2746.2) |
| white-lion-node1 | unix_read | 907.0 (216.8) | 994.5 (11.5) | 1025.5 (7.2) | 3047.0 (248.8) |
| white-lion-node1 | unix_write | 954.5 (230.5) | 1068.0 (19.2) | 1105.5 (49.2) | 3026.5 (168.2) |
| white-lion-node2 | existing_open_close | 1026.5 (484.0) | 3910.5 (112.0) | 1941.5 (7.5) | 3748.5 (218.2) |
| white-lion-node2 | file_read | 351.0 (148.8) | 553.0 (0.0) | 553.0 (1.5) | 1170.0 (20.0) |
| white-lion-node2 | file_write | 437.5 (200.8) | 730.0 (8.5) | 727.5 (18.8) | 1359.5 (35.0) |
| white-lion-node2 | fork_exec_wait | 305725.0 (5692.0) | 343354.5 (5015.0) | 316677.0 (2234.8) | 343280.5 (3485.8) |
| white-lion-node2 | missing_open | 667.0 (310.0) | 2299.5 (83.5) | 1260.5 (8.2) | 2095.0 (101.0) |
| white-lion-node2 | pipe_read | 282.5 (126.8) | 487.5 (12.0) | 486.0 (10.8) | 1086.0 (7.5) |
| white-lion-node2 | pipe_write | 296.5 (137.2) | 539.5 (21.8) | 533.0 (5.8) | 1147.5 (22.0) |
| white-lion-node2 | tcp_connect | 8558.0 (135.8) | 23556.5 (822.0) | 13446.0 (306.8) | 25567.0 (1507.0) |
| white-lion-node2 | tcp_recv | 2289.5 (1084.8) | 3618.0 (12.8) | 3454.0 (23.0) | 11518.5 (95.8) |
| white-lion-node2 | tcp_send | 2144.0 (1006.5) | 3681.5 (39.2) | 3385.0 (31.0) | 11714.0 (113.0) |
| white-lion-node2 | udp_recvfrom | 512.5 (238.2) | 842.0 (11.0) | 834.5 (15.0) | 2310.0 (37.5) |
| white-lion-node2 | udp_sendto | 1987.0 (929.0) | 3443.0 (4.8) | 3135.5 (33.8) | 11394.5 (125.8) |
| white-lion-node2 | unix_read | 643.5 (292.5) | 984.5 (17.8) | 998.5 (31.8) | 2784.5 (695.5) |
| white-lion-node2 | unix_write | 679.0 (310.5) | 1069.0 (28.0) | 1063.5 (38.2) | 2926.0 (76.8) |
