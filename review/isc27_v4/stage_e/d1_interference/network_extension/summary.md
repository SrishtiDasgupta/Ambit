# D1 network-channel extension

Percentages compare the changed arm with its neighboring baseline. DEFAULT uses OFF as its baseline. The remaining configurations use DEFAULT. The interquartile range is descriptive.

| Host | Threads | Change | Paired n | Loop time change %, median [Q1, Q3] |
|---|---:|---|---:|---|
| white-lion-node1 | 1 | no-dns | 6 | -2.983 [-5.432, 2.375] |
| white-lion-node1 | 1 | no-dns-connect | 6 | 0.801 [-2.423, 8.207] |
| white-lion-node1 | 8 | no-dns | 6 | -2.596 [-4.341, -1.305] |
| white-lion-node1 | 8 | no-dns-connect | 6 | -0.013 [-0.448, 1.443] |
| white-lion-node2 | 1 | no-dns | 6 | 1.640 [-0.224, 3.514] |
| white-lion-node2 | 1 | no-dns-connect | 6 | -1.080 [-3.239, -0.517] |
| white-lion-node2 | 8 | no-dns | 6 | 0.848 [-2.196, 2.147] |
| white-lion-node2 | 8 | no-dns-connect | 6 | 2.162 [-1.441, 5.285] |

Failed arms (0)
