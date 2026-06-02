"""Serve Qwen3.5-9B on Modal with vLLM (single H100).

Used as the baseline model for task validation runs.  The container
warms on first request and scales down after 15 min of no traffic.

Context length is controlled via ``QWEN_MAX_MODEL_LEN`` (defaults to
32768).  The Modal app name and per-replica concurrency are derived
from it so the 32K and 128K variants are independent deployments.

Deploy 32K (default)::

    modal deploy src/cooperdata/eval/serve/qwen_modal.py

Deploy 128K::

    QWEN_MAX_MODEL_LEN=131072 modal deploy src/cooperdata/eval/serve/qwen_modal.py

Endpoint is OpenAI-compatible at ``<serve.web_url>/v1``.
"""

import os

import modal

MODEL_NAME = "Qwen/Qwen3.5-9B"
N_GPU = 1
VLLM_PORT = 8000
MINUTES = 60

MAX_MODEL_LEN = int(os.environ.get("QWEN_MAX_MODEL_LEN", "32768"))
# 32K → 32 concurrent seqs; 128K → 8.  Each in-flight sequence pins KV
# cache proportional to context, so concurrency has to scale inversely.
MAX_NUM_SEQS = max(4, (32 * 32768) // MAX_MODEL_LEN)
CTX_LABEL = f"{MAX_MODEL_LEN // 1024}k"

vllm_image = (
    modal.Image.from_registry("nvidia/cuda:12.8.0-devel-ubuntu22.04", add_python="3.12")
    .entrypoint([])
    .uv_pip_install("vllm==0.19.0")
    .uv_pip_install("transformers==5.5.4", "huggingface-hub[hf_xet]>=0.36.0")
    # Bake QWEN_MAX_MODEL_LEN into the image so the container re-imports
    # this module with the same context length the deploying client used.
    # Without this, the container env is clean and MAX_MODEL_LEN falls
    # back to its 32768 default regardless of how the app was deployed.
    .env({"HF_XET_HIGH_PERFORMANCE": "1", "QWEN_MAX_MODEL_LEN": str(MAX_MODEL_LEN)})
)

app = modal.App(f"qwen35-9b-{CTX_LABEL}")

hf_cache_vol = modal.Volume.from_name("huggingface-cache", create_if_missing=True)
vllm_cache_vol = modal.Volume.from_name("vllm-cache", create_if_missing=True)


@app.function(
    image=vllm_image,
    gpu=f"H100:{N_GPU}",
    scaledown_window=15 * MINUTES,
    timeout=60 * MINUTES,
    volumes={
        "/root/.cache/huggingface": hf_cache_vol,
        "/root/.cache/vllm": vllm_cache_vol,
    },
)
@modal.concurrent(max_inputs=MAX_NUM_SEQS)
@modal.web_server(port=VLLM_PORT, startup_timeout=20 * MINUTES)
def serve():
    import subprocess

    cmd = [
        "vllm",
        "serve",
        MODEL_NAME,
        "--host",
        "0.0.0.0",
        "--port",
        str(VLLM_PORT),
        "--served-model-name",
        MODEL_NAME,
        "--tensor-parallel-size",
        str(N_GPU),
        "--max-model-len",
        str(MAX_MODEL_LEN),
        "--max-num-seqs",
        str(MAX_NUM_SEQS),
        "--gpu-memory-utilization",
        "0.92",
        "--dtype",
        "bfloat16",
        "--language-model-only",
        "--enable-auto-tool-choice",
        # Empirically Qwen3.5-9B's chat template emits Qwen3-Coder-style
        # XML (<tool_call><function=...><parameter=...>) and the hermes
        # parser cannot extract it — vLLM's docs list hermes as the Qwen3
        # parser but the 9B variant needs qwen3_coder/qwen3_xml.
        "--tool-call-parser",
        "qwen3_coder",
        # "--reasoning-parser",
        # "qwen3",
        "--enable-prefix-caching",
        "--enable-chunked-prefill",
        "--kv-cache-dtype",
        "fp8_e4m3",
    ]
    subprocess.Popen(cmd)
