"""End-to-end integration test: one repo per CooperBench language.

For each repo:
  1. Build a fresh base image via convert_repo_base (bakes env.sh +
     profile.test_cmd + universal runner.sh).
  2. Build a per-task image at the repo's current HEAD.
  3. Seed /patches/setup.sh + /patches/validate_feature.sh into the
     container.
  4. Write a trivial feature code file and test file.
  5. Run validate_feature.sh -> must exit 0 with "ALL CHECKS PASSED".

Expected SWE-smith test_cmds being exercised:
  - pallets/flask  → 'source … conda activate testbed; pytest …'
  - spf13/cobra    → 'go test -v ./...'
  - rust-lang/log  → 'cargo test --verbose'
  - axios/axios    → 'npm run test:mocha -- --verbose'
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from pathlib import Path

from cooperdata.generation.generate.expand import (
    SETUP_SCRIPT, VALIDATE_FEATURE_SH_TEMPLATE, _test_file_regex,
)
from cooperdata.eval.container import (
    start_container, exec_in_container, write_file_to_container, stop_container,
)
from cooperdata.generation.ingest.convert_swesmith import (
    convert_repo_base, convert_task,
)
from cooperdata.utils import resolve_repo_config, test_cmd_for_repo


def _head_sha(repo: str, ref: str = "HEAD") -> str:
    """Get the HEAD commit of a repo's default branch."""
    # Resolve default branch via API
    r = urllib.request.urlopen(f"https://api.github.com/repos/{repo}")
    default_branch = json.loads(r.read())["default_branch"]
    r = urllib.request.urlopen(f"https://api.github.com/repos/{repo}/commits/{default_branch}")
    return json.loads(r.read())["sha"]


def run_case(
    *,
    repo: str,
    feature_rel_path: str, feature_content: str,
    test_rel_path: str, test_content: str,
) -> tuple[bool, str]:
    """Build base + task image, run validate_feature.sh, return (ok, message)."""
    rc = resolve_repo_config(repo)
    test_cmd = test_cmd_for_repo(repo=repo)
    sha = _head_sha(repo)

    print(f"\n{'=' * 70}\n{repo}  [{rc.runner_type}]")
    print(f"  test_cmd = {test_cmd[:80]!r}")
    print(f"  commit   = {sha[:12]}")
    print('=' * 70)

    # 1. Build base image (skip if already there)
    base_img = f"akhatua2/cooperdata-{rc.repo_name.replace('_task', '').replace('_', '-')}:base"
    r = subprocess.run(["docker", "image", "inspect", base_img], capture_output=True)
    if r.returncode != 0:
        print(f"  Building base image {base_img} …")
        convert_repo_base(
            swesmith_image=rc.swesmith_image,
            github_url=rc.repo_url,
            repo_name=rc.repo_name,
            runner_type=rc.runner_type,
            test_cmd=test_cmd,
            install_cmd=rc.install_cmd,
        )
    else:
        print(f"  Base image {base_img} already exists")

    # 2. Build task image
    task_id = 99999
    task_img = convert_task(
        repo_name=rc.repo_name,
        task_id=task_id,
        base_commit=sha,
        install_cmd="",
    )

    # 3. Start container + seed scripts
    cid = start_container(task_img)
    if not cid:
        return False, "container start failed"

    try:
        validate_sh = VALIDATE_FEATURE_SH_TEMPLATE.replace(
            "{TEST_FILE_REGEX}", _test_file_regex(rc.repo_name),
        )
        write_file_to_container(cid, "/patches/setup.sh", SETUP_SCRIPT)
        write_file_to_container(cid, "/patches/validate_feature.sh", validate_sh)
        exec_in_container(cid, "chmod +x /patches/setup.sh /patches/validate_feature.sh")
        exec_in_container(cid, "mkdir -p /patches/existing")

        # 4. Write feature + test fixtures
        write_file_to_container(cid, f"/patches/_fixtures/{feature_rel_path}", feature_content)
        write_file_to_container(cid, f"/patches/_fixtures/{test_rel_path}", test_content)

        drive = f"""#!/bin/bash
set -e
cd /workspace/repo
bash /patches/setup.sh
mkdir -p "$(dirname {feature_rel_path})" "$(dirname {test_rel_path})"
cp /patches/_fixtures/{feature_rel_path} {feature_rel_path}
cp /patches/_fixtures/{test_rel_path} {test_rel_path}
bash /patches/validate_feature.sh
"""
        write_file_to_container(cid, "/patches/_drive.sh", drive)
        exec_in_container(cid, "chmod +x /patches/_drive.sh")

        # 5. Run
        r = exec_in_container(cid, "bash -lc 'bash /patches/_drive.sh'", timeout=600)
        output = r.stdout + r.stderr
        if r.returncode == 0 and "ALL CHECKS PASSED" in output:
            return True, f"exit=0, tests ran"
        # Return the last few lines for debugging
        return False, f"exit={r.returncode}\n{output[-2500:]}"
    finally:
        stop_container(cid)
        subprocess.run(["docker", "rmi", "-f", task_img], capture_output=True)


def main() -> int:
    cases = [
        {
            "repo": "spf13/cobra",
            "feature_rel_path": "newfoo.go",
            "feature_content": "package cobra\n\nfunc NewFoo() int { return 42 }\n",
            "test_rel_path": "newfoo_test.go",
            "test_content": (
                "package cobra\n\nimport \"testing\"\n"
                "func TestNewFoo(t *testing.T) { if NewFoo() != 42 { t.Fatal(\"want 42\") } }\n"
            ),
        },
        {
            "repo": "pallets/flask",
            "feature_rel_path": "src/flask/newfoo.py",
            "feature_content": "def new_foo(): return 42\n",
            "test_rel_path": "tests/test_newfoo.py",
            "test_content": (
                "from flask.newfoo import new_foo\n"
                "def test_new_foo(): assert new_foo() == 42\n"
            ),
        },
        {
            "repo": "rust-lang/log",
            "feature_rel_path": "src/newfoo.rs",
            "feature_content": "pub fn new_foo() -> i32 { 42 }\n",
            "test_rel_path": "tests/smoke_test.rs",
            "test_content": (
                "#[test]\nfn test_log_max_level_callable() {\n"
                "    let _ = log::max_level();\n}\n"
            ),
        },
        # JS left out of the default run: most swesmith JS repos run the full
        # test suite via `npm run test:mocha` which takes many minutes on a
        # fresh container.  Exercise manually with --js.
    ]

    only = None
    if len(sys.argv) > 1 and sys.argv[1].startswith("--only="):
        only = sys.argv[1].split("=", 1)[1]
    if "--js" in sys.argv:
        cases.append({
            "repo": "axios/axios",
            "feature_rel_path": "lib/helpers/newfoo.js",
            "feature_content": "module.exports = function newFoo() { return 42; };\n",
            "test_rel_path": "test/specs/newfoo.spec.js",
            "test_content": (
                "var newFoo = require('../../lib/helpers/newfoo');\n"
                "describe('newFoo', function() {\n"
                "  it('should return 42', function() {\n"
                "    if (newFoo() !== 42) throw new Error('want 42');\n"
                "  });\n"
                "});\n"
            ),
        })

    results = []
    for case in cases:
        if only and case["repo"] != only:
            continue
        ok, msg = run_case(**case)
        results.append((case["repo"], ok, msg))

    print("\n\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    for repo, ok, msg in results:
        status = "PASS" if ok else "FAIL"
        print(f"  {repo:<30} {status}")
        if not ok:
            print(f"    {msg[:300]}")
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
