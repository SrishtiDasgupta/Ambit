# S3 source status audit

The 15 `stopped` labels are the native terminal status for process lifecycle, successful exec and filesystem on login, once per S3 slot. The source auditor classifies each as `clean` after verifying the terminal, exit code and source-specific counters. Network-connect and DNS use `clean` directly in their native terminal formats. Worker evidence excerpts display the audited source status.

Each of the 15 streams had collector exit code zero, no native error, zero reported losses over the counters applicable to its schema, and an independently retained archive terminal digest. The audit JSON identifies each slot, stream and checked counter. [Terminal evidence](s3_status.json)
