from __future__ import annotations

import unidiff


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
