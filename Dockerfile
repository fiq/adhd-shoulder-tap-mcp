# adhd-shoulder-tap-mcp: speak in a container.
#   CPU (any Linux/macOS/Windows docker):  docker build --target cpu -t speak:cpu .
#   NVIDIA GPU (Linux + nvidia-container-toolkit): docker build --target gpu -t speak:gpu .
# Run it through docker/speak-docker, which mounts the host sound socket, models and state.
FROM python:3.12-slim AS base
RUN apt-get update \
 && apt-get install -y --no-install-recommends pulseaudio-utils \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY speak speak
COPY skills skills
COPY commands commands
COPY adapters adapters
# Host dirs are mounted here, so the gate, log and focus are shared with host agents.
ENV XDG_CONFIG_HOME=/data/config XDG_STATE_HOME=/data/state XDG_CACHE_HOME=/data/cache \
    PYTHONUNBUFFERED=1 SPEAK_LD_FIXED=1 HOME=/tmp

FROM base AS cpu
RUN pip install --no-cache-dir '.[kokoro]' 'onnxruntime==1.32.0' 'kokoro-onnx==0.6.1'
ENTRYPOINT ["speak"]

FROM base AS gpu
# onnxruntime-gpu with pip-shipped CUDA + cuDNN: no CUDA base image needed. Same module name as
# onnxruntime, so kokoro-onnx goes in without deps to stop it pulling the CPU build back in.
RUN pip install --no-cache-dir . \
 && pip install --no-cache-dir 'onnxruntime-gpu[cuda,cudnn]==1.32.0' 'numpy' 'espeakng-loader==0.2.4' 'phonemizer' 'colorlog' \
 && pip install --no-cache-dir --no-deps 'kokoro-onnx==0.6.1'
ENV ONNX_PROVIDER=CUDAExecutionProvider
ENTRYPOINT ["speak"]
