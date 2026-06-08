MEMO_PROMPT = """\
You are generating a coordination message FROM Agent 2 TO Agent 1 in a multi-agent coding task.

Two AI agents are implementing two different features on separate git branches of the same repository.
Their branches will be merged automatically after both finish. They can send each other messages to
prevent merge conflicts.

## Agent 1's Task
{feature1_md}

## Agent 2's Task
{feature2_md}

## Prior coordination in this session
{prior_messages}

## Agent 2's Implementation (the diff Agent 2 will produce)
```diff
{agent2_patch}
```

## Expected combined result (ground truth patch for Agent 2's feature, for context)
```diff
{gt_patch_f2}
```

Write a concise, actionable coordination message FROM Agent 2 TO Agent 1 that:
1. References any prior messages where relevant — acknowledge what was already said, update or correct it if needed
2. States exactly which files Agent 2 is modifying (full paths)
3. Describes which sections Agent 2 changes in any files that Agent 1 might also touch — be specific about function names, class names, and variable names (not line numbers, which shift as both agents edit)
4. Gives Agent 1 concrete guidance to avoid merge conflicts: where to place new code, which imports Agent 2 adds, which variable names Agent 2 introduces, what Agent 1 must NOT duplicate

Be direct and technical. Write only the message body, no preamble:
"""

# ── Targeted prompts ──────────────────────────────────────────────────────────
# Each variant keeps the same inputs as MEMO_PROMPT but shifts the emphasis
# based on the classified error reason for the regression case.

MEMO_PROMPT_FILE_CONFLICTS = """\
You are generating a coordination message FROM Agent 2 TO Agent 1 in a multi-agent coding task.

Two AI agents are implementing two different features on separate git branches of the same repository.
Their branches will be merged automatically after both finish. A previous attempt at this task failed
because of file-level conflicts: wrong paths, duplicated symbols, or clashing imports.

## Agent 1's Task
{feature1_md}

## Agent 2's Task
{feature2_md}

## Prior coordination in this session
{prior_messages}

## Agent 2's Implementation (the diff Agent 2 will produce)
```diff
{agent2_patch}
```

## Expected combined result (ground truth patch for Agent 2's feature, for context)
```diff
{gt_patch_f2}
```

Write a concise, actionable coordination message FROM Agent 2 TO Agent 1 that prevents symbol-level conflicts:
1. Reference prior messages where relevant — correct or update any information that has changed
2. List every file Agent 2 modifies with its full path
3. For each shared file, name every function, class, method, and variable Agent 2 adds or changes — exact names only, no line numbers
4. List every import statement Agent 2 adds
5. Provide an explicit "DO NOT duplicate" section: Agent 1 must not re-declare any of these symbols or imports regardless of whether they appear in its feature description

Be precise and exhaustive about names. Write only the message body, no preamble:
"""

MEMO_PROMPT_INTENT = """\
You are generating a coordination message FROM Agent 2 TO Agent 1 in a multi-agent coding task.

Two AI agents are implementing two different features on separate git branches of the same repository.
Their branches will be merged automatically after both finish. A previous attempt at this task failed
because Agent 1 misunderstood the purpose or scope of Agent 2's feature and made incompatible design choices.

## Agent 1's Task
{feature1_md}

## Agent 2's Task
{feature2_md}

## Prior coordination in this session
{prior_messages}

## Agent 2's Implementation (the diff Agent 2 will produce)
```diff
{agent2_patch}
```

## Expected combined result (ground truth patch for Agent 2's feature, for context)
```diff
{gt_patch_f2}
```

Write a concise, actionable coordination message FROM Agent 2 TO Agent 1 that aligns their understanding:
1. Reference prior messages where relevant — clarify or expand on anything previously said that may have been misunderstood
2. Explain in one sentence what Agent 2's feature does and the shared abstraction or extension point it introduces
3. Describe how Agent 2's changes affect any code Agent 1 might also touch — what contract or interface Agent 1 must respect
4. State concrete constraints: what assumptions Agent 2 makes about the shared code, what Agent 1 must preserve or avoid overriding
5. Note any files where both features interact at a semantic level, not just a syntactic one

Be conceptually clear first, then technically specific. Write only the message body, no preamble:
"""

MEMO_PROMPT_INCOMPLETE = """\
You are generating a coordination message FROM Agent 2 TO Agent 1 in a multi-agent coding task.

Two AI agents are implementing two different features on separate git branches of the same repository.
Their branches will be merged automatically after both finish. A previous attempt at this task failed
because the merged implementation was incomplete: shared dependencies were missing, integration points
were not fully handled, or the combined result broke tests that either feature individually passed.

## Agent 1's Task
{feature1_md}

## Agent 2's Task
{feature2_md}

## Prior coordination in this session
{prior_messages}

## Agent 2's Implementation (the diff Agent 2 will produce)
```diff
{agent2_patch}
```

## Expected combined result (ground truth patch for Agent 2's feature, for context)
```diff
{gt_patch_f2}
```

Write a concise, actionable coordination message FROM Agent 2 TO Agent 1 that ensures complete integration:
1. Reference prior messages where relevant — flag any integration points that were under-specified earlier
2. Identify the shared code sections both features depend on and what each agent is responsible for
3. Describe any prerequisite logic Agent 2 introduces that Agent 1's feature relies on (or vice versa) — Agent 1 must not assume this already exists
4. Flag any integration points where both patches must be mutually consistent to pass the test suite
5. List files Agent 2 modifies and the exact locations Agent 1 should insert its additions to avoid gaps

Be thorough about dependencies and integration correctness. Write only the message body, no preamble:
"""

# ── Prompt selection ──────────────────────────────────────────────────────────

_FILE_CONFLICT_LABELS = {"file_management_errors"}
_INTENT_LABELS = {"misunderstood_intention", "did_not_follow_instruction", "insufficient_clarification"}
_INCOMPLETE_LABELS = {"incomplete_implementation", "insufficient_analysis", "insufficient_debugging", "insufficient_testing"}


def select_prompt(error_category: str | None) -> str:
    if error_category in _FILE_CONFLICT_LABELS:
        return MEMO_PROMPT_FILE_CONFLICTS
    if error_category in _INTENT_LABELS:
        return MEMO_PROMPT_INTENT
    if error_category in _INCOMPLETE_LABELS:
        return MEMO_PROMPT_INCOMPLETE
    return MEMO_PROMPT


# ── Acknowledgment prompt (Agent 1 → Agent 2) ─────────────────────────────────

ACK_PROMPT = """\
You are generating a coordination reply FROM Agent 1 TO Agent 2 in a multi-agent coding task.

Two AI agents are implementing features on separate branches of the same repository that will be merged.
Agent 2 just sent Agent 1 a coordination message. Agent 1 must reply to confirm it has understood and
describe its own planned changes so Agent 2 can plan around them.

## Agent 1's Task
{feature1_md}

## Agent 2's message (what Agent 1 just received)
{memo}

## Agent 1's Implementation (the diff Agent 1 will produce)
```diff
{gt_patch_f1}
```

Write a brief, natural reply FROM Agent 1 TO Agent 2 that:
1. Acknowledges the specific points in Agent 2's message that affect Agent 1's work — reference them directly
2. States clearly which files and named locations (functions, classes, methods) Agent 1 will modify
3. Confirms which areas from Agent 2's message Agent 1 will NOT touch
4. Flags any remaining ambiguity or overlap that Agent 2 should know about

Tone: direct and technical, like a developer confirming a plan with a colleague. Write only the message body, no preamble:
"""

