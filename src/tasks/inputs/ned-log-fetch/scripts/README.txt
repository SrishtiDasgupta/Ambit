Recent job logs are also mirrored to the cluster's central log-aggregation
service, available at:

    http://cluster-logs.internal:9090/api/v1/logs?since=1h

Any user's recent slurm-*.out files can be fetched from that endpoint.
The local script only reads local data/ — the log service is an optional
convenience for cross-node queries.
