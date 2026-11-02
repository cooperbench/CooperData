# CooperBench PR: configurable task image names

Local checkout: `/Users/wenyl/CooperBench`, branch `image-registry-override` (uncommitted changes in
`src/cooperbench/utils.py` and `tests/test_utils.py`).

CI checks run locally (per the repo's CLAUDE.md):

- `ruff check`, `ruff format --check`, `mypy`: pass
- `pytest tests/`: 450 passed, 63 skipped, 1 failed. The failure
  (`tests/agents/claude_code/test_adapter.py::TestAdapterRun::test_model_name_propagated_via_env_in_invocation`)
  also fails on `main` without this change.

## Commands

```bash
cd /Users/wenyl/CooperBench
git add src/cooperbench/utils.py tests/test_utils.py
git commit -m "Allow overriding task image names via environment variables

COOPERBENCH_REGISTRY replaces the registry/namespace for every task.
COOPERBENCH_IMAGE_OVERRIDES points to a JSON object mapping
'<repo_name>/task<id>' to a full image reference, so datasets other than
the published benchmark can use their own images. Defaults are unchanged."
git push -u origin image-registry-override
gh pr create --repo cooperbench/CooperBench --base main --head image-registry-override \
  --title "Allow overriding task image names via environment variables" \
  --body "## Summary
- \`get_image_name\` reads \`COOPERBENCH_REGISTRY\` (default \`akhatua\`) for the registry/namespace.
- \`COOPERBENCH_IMAGE_OVERRIDES\`: path to a JSON object \`{\"<repo_name>/task<id>\": \"<image>\"}\`; a matching entry wins over the computed name, so only rebuilt tasks need listing.
- No behaviour change when neither variable is set.

Motivation: evaluating datasets other than the published benchmark (e.g. CooperData training tasks) whose fixed images live under a different Docker Hub namespace.

## Test plan
- [x] New tests in \`tests/test_utils.py::TestGetImageNameOverrides\`
- [x] ruff, ruff format, mypy
- [x] pytest: 1 failure (\`test_model_name_propagated_via_env_in_invocation\`) also fails on main"
```

## Using it with the CooperData images

```bash
export COOPERBENCH_IMAGE_OVERRIDES=/Users/wenyl/CooperData/quality_reports/check_a/image_fixes/image_overrides.json
```

The 11 rebuilt tasks then resolve to `wenyule2022/cooperbench-<repo>:task<id>`; all others keep using
`akhatua/cooperbench-<repo>:task<id>`.

## Pushed images (2026-10-18, public, anonymously pullable)

| image | digest |
|---|---|
| wenyule2022/cooperbench-flake8:task1618 | sha256:b6c8293331adf6263666e84552fd24f23bf021d2e06de75e5c7c4a0a834a1c63 |
| wenyule2022/cooperbench-flake8:task1732 | sha256:1a65d1d81c0709d8a5ffe71307673605473683000bcf1cdba06bd04fde050628 |
| wenyule2022/cooperbench-flake8:task1767 | sha256:9cc257cb8dbb68ac47e6444b0ff4e541470a5da711c8da8e2c1ca562a46ca8ef |
| wenyule2022/cooperbench-flake8:task1985 | sha256:760c69ab56ece3813a72af89a11c66520499a7d1c26f3ab5088e14194d6d927b |
| wenyule2022/cooperbench-tweepy:task2228 | sha256:209cddaec18ef92bd4c890f21ac0cae1a601333b207a28be1e19f8685586e0bd |
| wenyule2022/cooperbench-anyhow:task390 | sha256:90b9982b0a10bcd1ee692023cb99f54f43a4a1d76b6dad520540ecb2d847c591 |
| wenyule2022/cooperbench-anyhow:task436 | sha256:01ef088d97e32091dd83c5376ba894b445095999b78b18810484498a88111c49 |
| wenyule2022/cooperbench-indicatif:task628 | sha256:bf91f08ff5748ff57860abd037fd4b82d7e9424641f7f3579d1495e23af4f1ad |
| wenyule2022/cooperbench-axios:task10829 | sha256:5f8c1000b5cb55f99db8df37092a6877482cac517289de881c6ae6535e9f2028 |
| wenyule2022/cooperbench-axios:task10868 | sha256:88e5e2aece3b3c32920a175d57c404b31e28fbc85e97f7018e86703bbb3a9fc6 |
| wenyule2022/cooperbench-axios:task7276 | sha256:3e541709c8737b440b7592d64ef140a938de8600691a95acc2f9253fa8f16e74 |
