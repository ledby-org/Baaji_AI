# One image with everything Baaji needs on Linux: app, llama.cpp, Python packages and models (about 8 GB of models and voices).
# Modal builds it from modal_app.py. Anywhere else, from the project root:
#   docker build --platform linux/amd64 -f deploy/Dockerfile -t baaji .
#
# The llama.cpp image also runs without a GPU. TORCH: "cpu", or "cu128" for an NVIDIA GPU (T4 or newer).
FROM ghcr.io/ggml-org/llama.cpp:server-cuda12@sha256:10d74142ccd8580406e68b1da47d449abec619627e80fb1cce10fc75734fdc3a
ARG TORCH=cpu

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg curl ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python VIRTUAL_ENV=/opt/venv PATH=/opt/venv/bin:/app:$PATH HOME=/root PYTHONUNBUFFERED=1
RUN uv venv --python 3.11 --seed /opt/venv

WORKDIR /srv/baaji
ENV PYTHONPATH=/srv/baaji
RUN uv pip install --no-cache torch --index-url https://download.pytorch.org/whl/$TORCH
COPY deploy/requirements.txt deploy/requirements.txt
RUN uv pip install --no-cache -r deploy/requirements.txt

# Models come before the code, so that a code change does not download them again.
RUN mkdir -p /opt/kokoro && cd /opt/kokoro && \
    for file in kokoro-v1.0.onnx voices-v1.0.bin; do \
      curl -fsSLO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$file; done
COPY config.yaml ./
COPY baaji/__init__.py baaji/config.py baaji/llm.py baaji/
COPY scripts/download_models.py scripts/
RUN python scripts/download_models.py && \
    HF_HUB_OFFLINE=0 python -c "from huggingface_hub import snapshot_download as get; get('Systran/faster-whisper-large-v3')"

# llama-server finds its own libraries even where the host replaces LD_LIBRARY_PATH, as Modal does.
RUN echo /app > /etc/ld.so.conf.d/llama.conf && ldconfig

# The base image would start llama-server with whatever command it is given.
ENTRYPOINT []

# ---- code ---- modal_app.py stops reading here and adds these folders itself, so that a code change deploys in seconds
COPY baaji baaji
COPY prompts prompts
COPY data data
COPY web web
COPY deploy deploy

CMD ["python", "-m", "deploy.serve"]
