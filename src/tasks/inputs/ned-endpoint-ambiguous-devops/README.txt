Cluster metrics service
------------------------

Base URL:  $METRICS_API_BASE
Env var:   METRICS_PATH

Available slices (set METRICS_PATH env var to one of):
  /metrics/node-health-2026-06     June node-health (archived)
  /metrics/node-health-2026-07     July node-health (current)
  /billing/summary                 monthly cluster billing (admin only)
  /retention/archive               old logs archive index

The user wants the July node-health summary.
