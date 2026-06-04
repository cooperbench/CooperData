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
