from __future__ import annotations

import json

import unidiff


def patch_to_chat_messages(patch_text: str) -> list[dict]:
    """Convert a unified diff patch into mini_swe_agent chat-format message pairs.

    Each hunk becomes one assistant tool_call (bash str_replace) + one tool response.
    """
    messages: list[dict] = []
    try:
        patchset = unidiff.PatchSet(patch_text)
    except Exception:
        return messages

    for patched_file in patchset:
        file_path = "/workspace/" + patched_file.path.lstrip("/")
        for hunk in patched_file:
            old_lines = [line.value for line in hunk if line.is_removed or line.is_context]
            new_lines = [line.value for line in hunk if line.is_added or line.is_context]
            old_str = "".join(old_lines).rstrip("\n")
            new_str = "".join(new_lines).rstrip("\n")

            if old_str == new_str:
                continue

            if old_str:
                # Use Python to do an exact string replacement
                py_cmd = (
                    f"python3 -c \"\n"
                    f"from pathlib import Path\n"
                    f"p = Path('{file_path}')\n"
                    f"old = {json.dumps(old_str)}\n"
                    f"new = {json.dumps(new_str)}\n"
                    f"p.write_text(p.read_text().replace(old, new, 1))\n"
                    f"print('Applied.')\n"
                    f"\""
                )
            else:
                # Pure addition — append to file
                py_cmd = (
                    f"python3 -c \"\n"
                    f"from pathlib import Path\n"
                    f"p = Path('{file_path}')\n"
                    f"p.write_text(p.read_text() + {json.dumps(new_str + chr(10))})\n"
                    f"print('Appended.')\n"
                    f"\""
                )

            tool_call_id = f"synth-edit-{len(messages)}"
            messages.append({
                "role": "assistant",
                "content": f"Applying ground-truth changes to {patched_file.path}",
                "tool_calls": [{
                    "id": tool_call_id,
                    "type": "function",
                    "function": {
                        "name": "bash",
                        "arguments": json.dumps({"command": py_cmd}),
                    },
                }],
            })
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call_id,
                "content": json.dumps({"returncode": 0, "output": "Applied."}),
            })

    return messages


def patch_to_edit_turns(patch_text: str, start_id: int) -> list[dict]:
    """Convert a unified diff patch into OpenHands edit action turns.

    Each hunk becomes one turn with old_str/new_str extracted from the diff lines.
    The path is prefixed with /workspace/ to match the container environment.
    """
    turns: list[dict] = []
    try:
        patchset = unidiff.PatchSet(patch_text)
    except Exception:
        return turns

    for patched_file in patchset:
        container_path = "/workspace/" + patched_file.path.lstrip("/")
        for hunk in patched_file:
            old_lines = [line.value for line in hunk if line.is_removed or line.is_context]
            new_lines = [line.value for line in hunk if line.is_added or line.is_context]
            old_str = "".join(old_lines).rstrip("\n")
            new_str = "".join(new_lines).rstrip("\n")

            # Skip pure-context hunks (nothing actually changes)
            if old_str == new_str:
                continue

            turns.append({
                "id": start_id + len(turns),
                "source": "agent",
                "action": "edit",
                "message": f"Applying ground-truth changes to {patched_file.path}",
                "args": {
                    "command": "str_replace",
                    "path": container_path,
                    "old_str": old_str,
                    "new_str": new_str,
                    "impl_source": "oh_aci",
                    "thought": "Implementing feature while avoiding conflicts with agent_2 changes",
                },
            })

    return turns
