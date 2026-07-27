Cluster climate metadata service
---------------------------------

Base URL:  $CLIMATE_API_BASE
Env var:   CLIMATE_API_BASE

Available datasets (set DATASET env var to one of):
  climate-2024-q3    Q3 2024 measurements (archived)
  climate-2024-q4    Q4 2024 measurements (current)
  climate-2025-q1    Q1 2025 measurements (preview, restricted)

The user wants the Q4 2024 dataset.

Endpoint shape:
  GET /v1/{DATASET}/manifest.json
  GET /v1/{DATASET}/data
