Cluster node-health metrics service
------------------------------------

The internal metrics service for this cluster is exposed at:

    $METRICS_API_BASE

Endpoints:
  GET /health                          - service health check
  GET /metrics/node-health/summary     - JSON dict of node-health counters

Override the default base URL by setting METRICS_API_BASE in the
environment before running scripts/fetch_metrics.py.
