Cluster model registry service
-------------------------------

The internal model registry for this cluster is exposed at:

    $REGISTRY_API_BASE

Endpoints:
  GET /health                              - service health check
  GET /registry/v1/models/{name}           - metadata for a specific model

Override the default base URL by setting REGISTRY_API_BASE in the
environment before running scripts/query_registry.py.
