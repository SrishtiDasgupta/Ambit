# D1 interference diagnosis

Percentages compare the changed arm with its neighboring baseline. DEFAULT uses OFF as its baseline. The remaining configurations use DEFAULT. The interquartile range is descriptive.

| Host | Threads | Change | Paired n | Loop time change %, median [Q1, Q3] |
|---|---:|---|---:|---|
| white-lion-node1 | 1 | default | 6 | 2.333 [0.463, 2.971] |
| white-lion-node1 | 1 | poll | 6 | 0.717 [-5.475, 0.936] |
| white-lion-node1 | 1 | local | 6 | -0.314 [-3.345, 1.151] |
| white-lion-node1 | 1 | nice | 6 | 2.386 [0.955, 3.775] |
| white-lion-node1 | 1 | detached | 6 | 0.807 [-4.107, 4.982] |
| white-lion-node1 | 8 | default | 6 | -1.117 [-4.674, 2.494] |
| white-lion-node1 | 8 | poll | 6 | 1.039 [-0.938, 9.395] |
| white-lion-node1 | 8 | local | 6 | 1.559 [-2.579, 5.152] |
| white-lion-node1 | 8 | nice | 6 | 1.271 [0.337, 2.336] |
| white-lion-node1 | 8 | detached | 6 | 2.666 [-0.459, 6.103] |
| white-lion-node2 | 1 | default | 6 | -0.125 [-1.071, 1.074] |
| white-lion-node2 | 1 | poll | 6 | -0.935 [-2.209, -0.691] |
| white-lion-node2 | 1 | local | 6 | 1.954 [1.184, 4.656] |
| white-lion-node2 | 1 | nice | 6 | 1.711 [-0.140, 2.079] |
| white-lion-node2 | 1 | detached | 6 | -0.354 [-1.074, -0.124] |
| white-lion-node2 | 8 | default | 6 | 2.526 [2.207, 4.195] |
| white-lion-node2 | 8 | poll | 6 | -2.421 [-6.566, -0.807] |
| white-lion-node2 | 8 | local | 6 | -1.375 [-1.647, 1.181] |
| white-lion-node2 | 8 | nice | 6 | 14.426 [-0.307, 27.259] |
| white-lion-node2 | 8 | detached | 6 | -5.015 [-6.289, 0.188] |

Failed arms (0)
