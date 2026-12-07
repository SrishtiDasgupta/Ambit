# Fixed scenario attempts

| Slot | Attempt | Job IDs | Nodes | Failure point | Action |
| --- | --- | --- | --- | --- | --- |
| s1-01 | 1 | worker 15547 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s1-02 | 1 | worker 15548 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s1-03 | 1 | worker 15549 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s1-04 | 1 | worker 15550 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s1-05 | 1 | worker 15551 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s2-01 | 1 | cache 15552, members 15553 | white-lion-node1 | Shared-directory metadata barrier. AMBIT captured marker creation, the 90.15 s wait and exit. The stale directory view lies below syscall observation. | Retry authorized |
| s2-01 | 2 | cache 15554, members 15555 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | Accepted |
| s2-02 | 1 | cache 15556, members 15557 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s2-03 | 1 | cache 15558, members 15559 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s2-04 | 1 | cache 15560, members 15561 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s2-05 | 1 | cache 15562, members 15563 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s2b-01 | 1 | cache 15564, members 15565 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s2b-02 | 1 | cache 15566, members 15567 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s2b-03 | 1 | cache 15568, members 15569 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s2b-04 | 1 | cache 15570, members 15571 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s2b-05 | 1 | cache 15572, members 15573 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s3-01 | 1 | parent 15574, child 15575 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | Capture failure caused by a release defect. Admission assumed submissions came from login. Recovered Q3 is correct in AMBIT and unknown in V1–V4. Q5 remains unknown. | Excluded from acceptance |

## Stage F attempts

| Slot | Attempt | Job IDs | Nodes | Failure point | Action |
| --- | --- | --- | --- | --- | --- |
| s3-01 | 1 | child 15600, parent 15599 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s3-02 | 1 | child 15602, parent 15601 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s3-03 | 1 | child 15604, parent 15603 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s3-04 | 1 | child 15606, parent 15605 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s3-05 | 1 | child 15608, parent 15607 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s4-01 | 1 | worker 15609 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s4-02 | 1 | worker 15610 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s4-03 | 1 | worker 15611 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s4-04 | 1 | worker 15612 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
| s4-05 | 1 | worker 15613 | white-lion-node1, white-lion-node2, white-lion-node3, white-lion-node4 | None | accept |
