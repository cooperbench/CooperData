from __future__ import annotations

import json
from datetime import datetime, timezone

import redis as redis_lib


def seed_redis_message(redis_url: str, run_id: str, content: str) -> None:
    """
    Push a synthetic agent2 → agent1 message into Redis before Agent 1 starts.

    Cooperbench key schema:  {prefix}:{agent_id}:inbox
    where prefix = "run:{run_id}" (extracted from the URL hash fragment).
    """
    base_url = redis_url.split("#")[0]
    inbox_key = f"run:{run_id}:agent1:inbox"
    message = {
        "from": "agent2",
        "to": "agent1",
        "content": content,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    client = redis_lib.Redis.from_url(base_url)
    client.rpush(inbox_key, json.dumps(message))
    client.close()
