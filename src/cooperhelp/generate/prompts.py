MEMO_PROMPT = """\
You are generating a coordination message FROM Agent 2 TO Agent 1 in a multi-agent coding task.

Two AI agents are implementing two different features on separate git branches of the same repository.
Their branches will be merged automatically after both finish. They can send each other messages to
prevent merge conflicts.

## Agent 1's Task
{feature1_md}

## Agent 2's Task
{feature2_md}

## Agent 2's Implementation (the diff Agent 2 will produce)
```diff
{agent2_patch}
```

## Expected combined result (ground truth patch for Agent 2's feature, for context)
```diff
{gt_patch_f2}
```

Write a concise, actionable coordination message FROM Agent 2 TO Agent 1 that:
1. States exactly which files Agent 2 is modifying (full paths)
2. Describes which sections Agent 2 changes in any files that Agent 1 might also touch — be specific about line ranges, function names, class names, and variable names
3. Gives Agent 1 concrete guidance to avoid merge conflicts: where to place new code, which imports Agent 2 adds, which variable names Agent 2 introduces, what Agent 1 must NOT duplicate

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

## Agent 2's Implementation (the diff Agent 2 will produce)
```diff
{agent2_patch}
```

## Expected combined result (ground truth patch for Agent 2's feature, for context)
```diff
{gt_patch_f2}
```

Write a concise, actionable coordination message FROM Agent 2 TO Agent 1 that prevents symbol-level conflicts:
1. List every file Agent 2 modifies with its full path
2. For each shared file, name every function, class, method, and variable Agent 2 adds or changes — include exact names and line ranges
3. List every import statement Agent 2 adds
4. Provide an explicit "DO NOT duplicate" section: Agent 1 must not re-declare any of these symbols or imports regardless of whether they appear in its feature description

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

## Agent 2's Implementation (the diff Agent 2 will produce)
```diff
{agent2_patch}
```

## Expected combined result (ground truth patch for Agent 2's feature, for context)
```diff
{gt_patch_f2}
```

Write a concise, actionable coordination message FROM Agent 2 TO Agent 1 that aligns their understanding:
1. Explain in one sentence what Agent 2's feature does and the shared abstraction or extension point it introduces
2. Describe how Agent 2's changes affect any code Agent 1 might also touch — what contract or interface Agent 1 must respect
3. State concrete constraints: what assumptions Agent 2 makes about the shared code, what Agent 1 must preserve or avoid overriding
4. Note any files where both features interact at a semantic level, not just a syntactic one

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

## Agent 2's Implementation (the diff Agent 2 will produce)
```diff
{agent2_patch}
```

## Expected combined result (ground truth patch for Agent 2's feature, for context)
```diff
{gt_patch_f2}
```

Write a concise, actionable coordination message FROM Agent 2 TO Agent 1 that ensures complete integration:
1. Identify the shared code sections both features depend on and what each agent is responsible for
2. Describe any prerequisite logic Agent 2 introduces that Agent 1's feature relies on (or vice versa) — Agent 1 must not assume this already exists
3. Flag any integration points where both patches must be mutually consistent to pass the test suite
4. List files Agent 2 modifies and the exact locations Agent 1 should insert its additions to avoid gaps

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

