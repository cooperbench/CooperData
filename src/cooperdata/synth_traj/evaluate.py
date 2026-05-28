"""Critical evaluation of synthesized trajectories.

Walks logs/synth_traj/<run>/coop/<repo>/<task>/<pair>/ and reports:
  - step counts vs target [30-50]
  - submission ritual presence + correctness
  - coop quality: status vs technical, count, channels used
  - tool_result alignment sanity check
  - cost
  - obvious flaws (placeholder text, identical refs across pairs, etc.)
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path


STATUS_PATTERNS = [
    r"^starting work on",
    r"^working on (adding|feature|implement)",
    r"^reading the codebase",
    r"^i.{0,3}ll (update|post|keep)",
    r"^completed.{0,40}pushing",
    r"^posting update",
    r"^i.{0,3}ll (be )?modifying",
    r"^i am working on",
    r"^i.m working on",
]
TECHNICAL_HINTS = [
    "line ", "lines ", "function ", "macro ", "trait ", "test ", "tests ",
    "regex", "pattern", "field", "arg", "parser", "token", "delimit",
    "merge conflict", "rebase", "branch", "team/", "src/", "module",
    "?", "do you", "did you", "have you", "should i", "should we",
    "instead", "skip", "defer", "hand off", "split", "warn", "gotcha",
    "diff", "stack", "frame", "import",
]


def classify_msg(msg: str) -> str:
    m = msg.lower().strip()
    for pat in STATUS_PATTERNS:
        if re.search(pat, m):
            return "status"
    if "?" in msg or any(h in m for h in TECHNICAL_HINTS):
        return "technical"
    return "neutral"


def submission_check(messages: list[dict]) -> dict:
    """Inspect the final few tool calls for a clean submission ritual."""
    bash_cmds = []
    for m in messages[-12:]:
        if m.get("role") == "assistant" and m.get("tool_calls"):
            tc = m["tool_calls"][0]
            if tc["function"]["name"] in ("Bash", "bash"):
                try:
                    args = json.loads(tc["function"]["arguments"])
                    bash_cmds.append(args.get("command", ""))
                except Exception:
                    pass
    has_diff_write = any(
        ("git diff" in c and "patch.txt" in c and ">" in c and "team/main" not in c)
        for c in bash_cmds
    )
    has_sanity = any(
        c.startswith(("cat /workspace/repo/patch.txt", "cat patch.txt",
                      "wc -l /workspace/repo/patch.txt", "head"))
        for c in bash_cmds
    )
    last_cmd = bash_cmds[-1] if bash_cmds else ""
    return {
        "has_clean_diff_write": has_diff_write,
        "has_sanity_check": has_sanity,
        "last_cmd": last_cmd[:80],
        "ok": has_diff_write and has_sanity,
    }


def evaluate_pair(pair_dir: Path) -> dict:
    convo_path = pair_dir / "conversation.json"
    convo = json.loads(convo_path.read_text()) if convo_path.exists() else []
    meta_path = pair_dir / "_synthesis_meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}

    traj_files = sorted([f for f in pair_dir.glob("*_traj.json")])
    per_agent = {}
    for tf in traj_files:
        td = json.loads(tf.read_text())
        msgs = td["messages"]
        n_calls = sum(1 for m in msgs if m.get("role") == "assistant" and m.get("tool_calls"))
        sub = submission_check(msgs)
        per_agent[tf.stem] = {
            "raw_steps": td.get("raw_steps"),
            "kept_steps": td.get("kept_steps"),
            "actual_calls": n_calls,
            "in_range": 30 <= n_calls <= 50,
            "submission": sub,
            "tool_call_distrib": _tool_distrib(msgs),
        }

    # Coop quality
    coop_count = len(convo)
    types = [classify_msg(c["message"]) for c in convo]
    coop_quality = {
        "count": coop_count,
        "technical": types.count("technical"),
        "status": types.count("status"),
        "neutral": types.count("neutral"),
        "uses_targeted_send": any(c["to"] != "*" for c in convo),
        "uses_broadcast": any(c["to"] == "*" for c in convo),
    }

    # Sanity: any tool result with "No such tool available" attributed to a different tool?
    mismatch_signs = []
    for tf in traj_files:
        td = json.loads(tf.read_text())
        msgs = td["messages"]
        for i in range(len(msgs) - 1):
            if msgs[i].get("role") == "assistant" and msgs[i].get("tool_calls") \
                    and msgs[i+1].get("role") == "tool":
                tool_name = msgs[i]["tool_calls"][0]["function"]["name"]
                result = msgs[i+1].get("content", "")
                if "No such tool available" in result and tool_name in ("Read", "Edit", "Grep", "Bash"):
                    mismatch_signs.append({"file": tf.name, "tool": tool_name,
                                           "result_snippet": result[:80]})

    return {
        "pair": str(pair_dir).split("/coop/")[-1],
        "cost_usd": meta.get("meta", {}).get("cost_usd"),
        "input_tokens": meta.get("meta", {}).get("input_tokens"),
        "output_tokens": meta.get("meta", {}).get("output_tokens"),
        "agents": per_agent,
        "coop_quality": coop_quality,
        "mismatch_signs": mismatch_signs,
        "conversation_sample": [c["message"][:140] for c in convo],
    }


def _tool_distrib(msgs: list[dict]) -> dict:
    from collections import Counter
    c = Counter()
    for m in msgs:
        if m.get("role") == "assistant" and m.get("tool_calls"):
            c[m["tool_calls"][0]["function"]["name"]] += 1
    return dict(c)


def main(root: str):
    pairs = sorted(Path(root).glob("*/*/*"))
    pairs = [p for p in pairs if (p / "conversation.json").exists() or list(p.glob("*_traj.json"))]
    print(f"Evaluating {len(pairs)} pairs\n")
    rows = []
    for p in pairs:
        try:
            rows.append(evaluate_pair(p))
        except Exception as e:
            print(f"  {p}: FAILED {e}")

    # Summary table
    print(f"{'pair':50s}  {'cost':>6}  {'agents':>10}  {'sub_ok':>6}  {'coop':>4} (t/s)  {'mismatch':>8}")
    for r in rows:
        agent_cnts = "/".join(str(a["actual_calls"]) for a in r["agents"].values())
        all_in = all(a["in_range"] for a in r["agents"].values())
        sub_ok = all(a["submission"]["ok"] for a in r["agents"].values())
        cq = r["coop_quality"]
        mm = len(r["mismatch_signs"])
        flag = "" if all_in else " !"
        print(f"  {r['pair']:48s}  ${r['cost_usd'] or 0:>5.2f}  {agent_cnts:>10}{flag:2s}  {'Y' if sub_ok else 'N':>6}  {cq['count']:>4} ({cq['technical']}/{cq['status']})  {mm:>8}")
    print()
    # totals
    tot_cost = sum(r["cost_usd"] or 0 for r in rows)
    tot_status = sum(r["coop_quality"]["status"] for r in rows)
    tot_tech = sum(r["coop_quality"]["technical"] for r in rows)
    tot_neutral = sum(r["coop_quality"]["neutral"] for r in rows)
    print(f"Total cost: ${tot_cost:.2f}")
    print(f"Coop message classifications across all pairs: technical={tot_tech}  status={tot_status}  neutral={tot_neutral}")
    print(f"Pairs with all agents in [30,50] range: {sum(1 for r in rows if all(a['in_range'] for a in r['agents'].values()))}/{len(rows)}")
    print(f"Pairs with clean submission ritual on both agents: {sum(1 for r in rows if all(a['submission']['ok'] for a in r['agents'].values()))}/{len(rows)}")
    print(f"Pairs with tool_result mismatches: {sum(1 for r in rows if r['mismatch_signs'])}/{len(rows)}")
    print()
    # Show a couple sample conversations
    for r in rows[:3]:
        print(f"--- conversation: {r['pair']} ---")
        for m in r["conversation_sample"]:
            print(f"   {m}")
        print()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/Users/arpan/Desktop/personal/CooperData/logs/synth_traj/qwen-coop-claude-code/coop")
