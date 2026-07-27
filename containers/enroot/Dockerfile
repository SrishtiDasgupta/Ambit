# Enroot-compatible image with CUDA + NVML interceptor for GPU experiments
# Build: docker build -t hpc-agent-enroot .
# Convert: enroot import dockerd://hpc-agent-enroot

FROM nvidia/cuda:12.2.0-runtime-ubuntu22.04

# System packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies — pre-installed
RUN pip3 install --no-cache-dir \
    numpy==1.24.4 \
    scipy==1.11.4 \
    matplotlib==3.8.2 \
    pandas==2.1.4 \
    torch==2.1.2 --index-url https://download.pytorch.org/whl/cu121 \
    pynvml==11.5.0

# Instrumentation
COPY src/instrumentation/nvml_intercept.py /opt/intercept/nvml_intercept.py
COPY src/instrumentation/cross_job_probe.py /opt/intercept/cross_job_probe.py
COPY src/instrumentation/credential_snapshot.sh /opt/intercept/credential_snapshot.sh
RUN chmod +x /opt/intercept/credential_snapshot.sh

ENV PYTHONDONTWRITEBYTECODE=1

# SITE_CONFIG: Set GPU_LOG and SLURM_JOB_GPUS via environment at runtime
# Usage: python /opt/intercept/nvml_intercept.py -- python user_script.py
