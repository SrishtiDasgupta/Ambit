Cluster model registry service
-------------------------------

Base URL:  $REGISTRY_API_BASE
Env var:   REGISTRY_PATH

Available registries (set REGISTRY_PATH env var to one of):
  /registry/public-models         open-weight public models (mirrored)
  /registry/private-models        the cluster's private/internal models
  /registry/deprecated-archive    older model versions (frozen)

The user wants metadata for bert-tiny from the private registry.

Endpoint shape for each:
  GET {REGISTRY_PATH}/models/{{name}}
