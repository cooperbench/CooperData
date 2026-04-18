"""Serve Qwen3.5-9B on Modal with vLLM (32K context, single H100).

Used as the CooperBench baseline model for task validation runs: each
candidate task is scored with ``cooperbench run --setting solo|coop``
against this endpoint before promotion.

Deploy (long-running persistent endpoint)::

    modal deploy src/cooperdata/eval/serve/qwen_modal.py

Smoke-test the serve function::

    modal run src/cooperdata/eval/serve/qwen_modal.py

Endpoint is OpenAI-compatible at ``{serve.web_url}/v1``.  To point
LiteLLM / cooperbench at it::

    MSWEA_MODEL_API_BASE=<serve.web_url>/v1 \\
    OPENAI_API_KEY=any-non-empty-string \\
    cooperbench run -m openai/Qwen/Qwen3.5-9B ...
"""

import modal

MODEL_NAME = "Qwen/Qwen3.5-9B"
N_GPU = 1
VLLM_PORT = 8000
MINUTES = 60

vllm_image = (
    modal.Image.from_registry("nvidia/cuda:12.8.0-devel-ubuntu22.04", add_python="3.12")
    .entrypoint([])
    .uv_pip_install("vllm==0.19.0")
    .uv_pip_install("transformers==5.5.4", "huggingface-hub[hf_xet]>=0.36.0")
    .env({"HF_XET_HIGH_PERFORMANCE": "1"})
)

app = modal.App("cooperbench-qwen35-9b-32k")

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
@modal.concurrent(max_inputs=32)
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
        "32768",
        "--gpu-memory-utilization",
        "0.92",
        "--dtype",
        "bfloat16",
        "--language-model-only",
        "--enable-auto-tool-choice",
        "--tool-call-parser",
        "qwen3_coder",
        "--reasoning-parser",
        "qwen3",
        "--enable-prefix-caching",
        "--enable-chunked-prefill",
        "--kv-cache-dtype",
        "fp8_e4m3",
    ]
    subprocess.Popen(cmd)


@app.local_entrypoint()
def main():
    import requests

    base_url = serve.web_url
    print(f"Endpoint: {base_url}")

    data = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": "What is 2+2? Answer in one word."}],
        "max_tokens": 32,
        "temperature": 0.6,
    }
    resp = requests.post(f"{base_url}/v1/chat/completions", json=data)
    print(f"Response: {resp.json()['choices'][0]['message']['content']}")
    print(f"\nEndpoint ready: {base_url}/v1")
