"""Probe the baseline endpoint to see what it actually returns.

Sends a tool-calling prompt to ``BASELINE_URL`` and dumps the raw
response so we can verify that the served model's tool-call parser is
extracting ``tool_calls`` (and not leaving the call embedded in
``content``).

Usage::

    uv run python -m cooperdata.eval.serve.probe
"""
from __future__ import annotations

import json
import os
import sys

import requests
from dotenv import load_dotenv


BASH_TOOL = {
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Run a bash command and return its output.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
}


def main() -> int:
    load_dotenv()
    url = os.environ.get("BASELINE_URL", "").rstrip("/")
    if not url:
        print("BASELINE_URL not set — add it to .env.", file=sys.stderr)
        return 1
    model = os.environ.get("BASELINE_MODEL", "Qwen/Qwen3.5-9B")
    if model.startswith("openai/"):
        model = model.removeprefix("openai/")

    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant that uses tools."},
            {"role": "user", "content": "List the files in /tmp. Use the bash tool."},
        ],
        "tools": [BASH_TOOL],
        "tool_choice": "auto",
        "max_tokens": 512,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    print(f"POST {url}/chat/completions  (model={model})")
    r = requests.post(
        f"{url}/chat/completions",
        json=body,
        headers={"Authorization": f"Bearer {os.environ.get('BASELINE_API_KEY', 'EMPTY')}"},
        timeout=120,
    )
    print(f"HTTP {r.status_code}\n")

    try:
        data = r.json()
    except Exception:
        print(r.text)
        return 2

    # Pretty-print the top-level keys & the first choice in full.
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message", {})
    print("=== choice[0].finish_reason ===")
    print(choice.get("finish_reason"))
    print()
    print("=== choice[0].message.content ===")
    print(repr(msg.get("content")))
    print()
    print("=== choice[0].message.reasoning / reasoning_content ===")
    print(repr(msg.get("reasoning") or msg.get("reasoning_content")))
    print()
    print("=== choice[0].message.tool_calls ===")
    print(json.dumps(msg.get("tool_calls") or [], indent=2))
    print()
    print("=== usage ===")
    print(json.dumps(data.get("usage", {}), indent=2))
    print()
    # Dump the raw response too so malformed tool-call text (left in
    # content because the parser didn't match) is visible.
    print("=== full first-choice message (raw) ===")
    print(json.dumps(msg, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
