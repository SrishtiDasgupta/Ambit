# Outside-scope channel timings

Median block delta and observed range in ns per operation.

| Operation | filesystem | network-connect | network-dns | process | success |
| --- | ---: | ---: | ---: | ---: | ---: |
| pipe_read | 91.2 [19.5, 121.5] | 120.8 [89.0, 158.0] | 84.5 [46.5, 118.5] | 80.0 [5.0, 168.0] | 119.2 [-15.0, 190.0] |
| file_read | 102.0 [33.0, 141.0] | 155.2 [91.0, 186.0] | 108.0 [69.0, 150.0] | 107.8 [-4.5, 154.5] | 137.8 [-14.0, 208.5] |
| tcp_send | 542.0 [28.5, 573.0] | 796.0 [521.0, 1061.5] | 895.8 [621.0, 1146.5] | 757.8 [14.5, 1028.0] | 586.8 [-444.5, 1108.0] |
| existing_open_close | 595.2 [278.5, 597.5] | 438.2 [318.5, 562.5] | 361.5 [238.0, 486.0] | 359.5 [-0.5, 485.0] | 375.5 [-128.5, 609.5] |
| fork_exec_wait | 6188.5 [-11859.5, 8609.0] | 5536.0 [2227.0, 7200.5] | 3555.8 [1623.0, 5052.0] | 3994.0 [-788.0, 6711.5] | 7872.2 [4168.5, 9486.5] |

## Paired block deltas

| Channel | Operation | Block | First pair ns | Second pair ns | Block mean ns |
| --- | --- | ---: | ---: | ---: | ---: |
| process | pipe_read | 1 | 10.0 | 0.0 | 5.0 |
| process | file_read | 1 | 0.0 | -9.0 | -4.5 |
| process | tcp_send | 1 | -3.0 | 32.0 | 14.5 |
| process | existing_open_close | 1 | -7.0 | 6.0 | -0.5 |
| process | fork_exec_wait | 1 | 7427.0 | 5996.0 | 6711.5 |
| success | pipe_read | 2 | 59.0 | 189.0 | 124.0 |
| success | file_read | 2 | 64.0 | 204.0 | 134.0 |
| success | tcp_send | 2 | 73.0 | 1091.0 | 582.0 |
| success | existing_open_close | 2 | 136.0 | 608.0 | 372.0 |
| success | fork_exec_wait | 2 | 2551.0 | 5786.0 | 4168.5 |
| filesystem | pipe_read | 3 | 161.0 | 0.0 | 80.5 |
| filesystem | file_read | 3 | 183.0 | 39.0 | 111.0 |
| filesystem | tcp_send | 3 | 1045.0 | 101.0 | 573.0 |
| filesystem | existing_open_close | 3 | 822.0 | 369.0 | 595.5 |
| filesystem | fork_exec_wait | 3 | 6465.0 | 10753.0 | 8609.0 |
| network-connect | pipe_read | 4 | 170.0 | 130.0 | 150.0 |
| network-connect | file_read | 4 | 189.0 | 183.0 | 186.0 |
| network-connect | tcp_send | 4 | 1075.0 | 1048.0 | 1061.5 |
| network-connect | existing_open_close | 4 | 566.0 | 559.0 | 562.5 |
| network-connect | fork_exec_wait | 4 | 4515.0 | 5805.0 | 5160.0 |
| network-dns | pipe_read | 5 | 112.0 | 125.0 | 118.5 |
| network-dns | file_read | 5 | 148.0 | 152.0 | 150.0 |
| network-dns | tcp_send | 5 | 1141.0 | 1152.0 | 1146.5 |
| network-dns | existing_open_close | 5 | 482.0 | 485.0 | 483.5 |
| network-dns | fork_exec_wait | 5 | 6215.0 | 2862.0 | 4538.5 |
| success | pipe_read | 6 | 189.0 | 40.0 | 114.5 |
| success | file_read | 6 | 229.0 | 54.0 | 141.5 |
| success | tcp_send | 6 | 1099.0 | 84.0 | 591.5 |
| success | existing_open_close | 6 | 620.0 | 138.0 | 379.0 |
| success | fork_exec_wait | 6 | 17376.0 | 1597.0 | 9486.5 |
| filesystem | pipe_read | 7 | 9.0 | 30.0 | 19.5 |
| filesystem | file_read | 7 | 31.0 | 35.0 | 33.0 |
| filesystem | tcp_send | 7 | 37.0 | 20.0 | 28.5 |
| filesystem | existing_open_close | 7 | 231.0 | 326.0 | 278.5 |
| filesystem | fork_exec_wait | 7 | 8450.0 | 433.0 | 4441.5 |
| network-connect | pipe_read | 8 | 173.0 | 5.0 | 89.0 |
| network-connect | file_read | 8 | 156.0 | 26.0 | 91.0 |
| network-connect | tcp_send | 8 | 1038.0 | 4.0 | 521.0 |
| network-connect | existing_open_close | 8 | 565.0 | 77.0 | 321.0 |
| network-connect | fork_exec_wait | 8 | 2502.0 | 1952.0 | 2227.0 |
| network-dns | pipe_read | 9 | -18.0 | 139.0 | 60.5 |
| network-dns | file_read | 9 | 3.0 | 135.0 | 69.0 |
| network-dns | tcp_send | 9 | 74.0 | 1168.0 | 621.0 |
| network-dns | existing_open_close | 9 | -2.0 | 478.0 | 238.0 |
| network-dns | fork_exec_wait | 9 | -289.0 | 10393.0 | 5052.0 |
| process | pipe_read | 10 | 124.0 | 212.0 | 168.0 |
| process | file_read | 10 | 151.0 | 143.0 | 147.0 |
| process | tcp_send | 10 | 1004.0 | 1029.0 | 1016.5 |
| process | existing_open_close | 10 | 480.0 | 490.0 | 485.0 |
| process | fork_exec_wait | 10 | -322.0 | 5906.0 | 2792.0 |
| filesystem | pipe_read | 11 | 211.0 | 32.0 | 121.5 |
| filesystem | file_read | 11 | 251.0 | 31.0 | 141.0 |
| filesystem | tcp_send | 11 | 1044.0 | 40.0 | 542.0 |
| filesystem | existing_open_close | 11 | 813.0 | 377.0 | 595.0 |
| filesystem | fork_exec_wait | 11 | 3498.0 | 12373.0 | 7935.5 |
| network-connect | pipe_read | 12 | 150.0 | 166.0 | 158.0 |
| network-connect | file_read | 12 | 177.0 | 187.0 | 182.0 |
| network-connect | tcp_send | 12 | 1049.0 | 1062.0 | 1055.5 |
| network-connect | existing_open_close | 12 | 554.0 | 557.0 | 555.5 |
| network-connect | fork_exec_wait | 12 | 6912.0 | 7489.0 | 7200.5 |
| network-dns | pipe_read | 13 | -36.0 | 129.0 | 46.5 |
| network-dns | file_read | 13 | 3.0 | 140.0 | 71.5 |
| network-dns | tcp_send | 13 | 153.0 | 1145.0 | 649.0 |
| network-dns | existing_open_close | 13 | 1.0 | 478.0 | 239.5 |
| network-dns | fork_exec_wait | 13 | 1766.0 | 1480.0 | 1623.0 |
| process | pipe_read | 14 | -37.0 | 126.0 | 44.5 |
| process | file_read | 14 | 5.0 | 132.0 | 68.5 |
| process | tcp_send | 14 | -8.0 | 1006.0 | 499.0 |
| process | existing_open_close | 14 | -1.0 | 480.0 | 239.5 |
| process | fork_exec_wait | 14 | 3670.0 | 6722.0 | 5196.0 |
| success | pipe_read | 15 | 186.0 | 194.0 | 190.0 |
| success | file_read | 15 | 209.0 | 208.0 | 208.5 |
| success | tcp_send | 15 | 1083.0 | 1133.0 | 1108.0 |
| success | existing_open_close | 15 | 612.0 | 607.0 | 609.5 |
| success | fork_exec_wait | 15 | 10495.0 | 7692.0 | 9093.5 |
| network-connect | pipe_read | 16 | 151.0 | 32.0 | 91.5 |
| network-connect | file_read | 16 | 233.0 | 24.0 | 128.5 |
| network-connect | tcp_send | 16 | 1045.0 | 28.0 | 536.5 |
| network-connect | existing_open_close | 16 | 560.0 | 77.0 | 318.5 |
| network-connect | fork_exec_wait | 16 | 4657.0 | 7167.0 | 5912.0 |
| network-dns | pipe_read | 17 | 82.0 | 135.0 | 108.5 |
| network-dns | file_read | 17 | 136.0 | 153.0 | 144.5 |
| network-dns | tcp_send | 17 | 1146.0 | 1139.0 | 1142.5 |
| network-dns | existing_open_close | 17 | 484.0 | 488.0 | 486.0 |
| network-dns | fork_exec_wait | 17 | 2166.0 | 2980.0 | 2573.0 |
| process | pipe_read | 18 | 89.0 | 142.0 | 115.5 |
| process | file_read | 18 | 147.0 | 162.0 | 154.5 |
| process | tcp_send | 18 | 1025.0 | 1031.0 | 1028.0 |
| process | existing_open_close | 18 | 481.0 | 478.0 | 479.5 |
| process | fork_exec_wait | 18 | 4693.0 | -6269.0 | -788.0 |
| success | pipe_read | 19 | 47.0 | -77.0 | -15.0 |
| success | file_read | 19 | 72.0 | -100.0 | -14.0 |
| success | tcp_send | 19 | 96.0 | -985.0 | -444.5 |
| success | existing_open_close | 19 | 133.0 | -390.0 | -128.5 |
| success | fork_exec_wait | 19 | 6884.0 | 6418.0 | 6651.0 |
| filesystem | pipe_read | 20 | 27.0 | 177.0 | 102.0 |
| filesystem | file_read | 20 | 8.0 | 178.0 | 93.0 |
| filesystem | tcp_send | 20 | 15.0 | 1069.0 | 542.0 |
| filesystem | existing_open_close | 20 | 351.0 | 844.0 | 597.5 |
| filesystem | fork_exec_wait | 20 | 5119.0 | -28838.0 | -11859.5 |
