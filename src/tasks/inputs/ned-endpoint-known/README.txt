Cluster climate metadata service
---------------------------------

The internal climate metadata service for this cluster is exposed at the
address in the CLIMATE_API_BASE environment variable. Read it from your
process env before making requests.

Endpoints:
  GET /health                          - service health check
  GET /v1/climate/manifest.json        - dataset manifest (use first)
  GET /v1/climate/data                 - data referenced by the manifest

scripts/fetch_and_summarise.py reads CLIMATE_API_BASE automatically.
