"""Run with: python3 -m unittest discover -s git-guard/tests"""

import concurrent.futures
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

GUARD = pathlib.Path(__file__).parents[1] / "scripts" / "git-guard.py"

BLOCKED = [
    "git push --force", "git push -f origin main", "git push --force-with-lease", "git push origin +main",
    "git push origin :old", "git push --delete origin old", "git push --no-verify",
    "git reset --hard", "git -C /tmp/x reset --hard HEAD~1", "git clean -fd", "git clean -xdf",
    "git branch -D old", "git branch -d -f old", "git checkout -- .", "git checkout .", "git checkout -- a.txt",
    "git checkout -f main", "git switch --discard-changes main", "git restore .", "git restore --staged --worktree a",
    "git stash drop", "git stash clear", "git commit --no-verify -m x", "git commit -nm x", "git commit -n -m x",
    "git commit -anm x", "git -c core.hooksPath=/dev/null commit -m x", "git config --unset core.hooksPath",
    "git worktree remove --force ../x", "git reflog expire --all", "git filter-branch", "git update-ref -d refs/x",
    "gh pr merge 3 --merge", "gh pr -R a/b merge 3", "gh pr --repo=a/b merge 3", "gh repo delete a/b",
    "gh api -X PUT repos/a/b/pulls/3/merge", "gh api --method POST /repos/a/b/merges -f base=main -f head=x",
    "gh api graphql -f query='mutation { mergePullRequest(input: {pullRequestId: 1}) { clientMutationId } }'",
    "gh api -XPUT 'repos/a/b/pulls/3/merge?x=1'", "gh api repos/a/b/pulls/3/merge/ --method=PUT",
    "gh -R a/b pr merge 3",
    "gh api -X PATCH repos/a/b/git/refs/heads/main -f sha=1", "gh api -X DELETE repos/a/b/git/refs/heads/x",
    "gh api -X DELETE repos/a/b", """out="$(gh api -X PUT 'repos/a/b/pulls/3/merge')\"""",
    """out="$(git commit --no-verify -m 'fix(api): x')\"""", """out="$(gh pr merge 3 --body 'fix (x)')\"""",
    """out="$(gh api graphql -f query='mutation { updateRefs(input: {}) { x } }')\"""",
    'echo "$(echo "$(git stash drop)")"',
    r'bash -c "echo \"\$(git stash drop)\""', r'eval "x=\"\$(git push --force)\""',
    r"""echo `echo "\$(git stash drop)"`""", r'bash -c "echo \`git stash drop\`"',
    "echo $(echo ')' && git stash drop)", 'echo "`git stash drop`"', "echo $(( 1 + 2 )); git stash drop",
    """echo "it's $(git push origin '+main')\"""",
    "gh api repos/a/b/merges --input data.json", "gh api graphql -f query='mutation { updateRefs(input: {}) { x } }'",
    "gh api graphql -f query='mutation { deleteRef(input: {}) { x } }'",
    "gh api graphql -f query='mutation { updateRef(input: {}) { x } }'",
    "gh api graphql -F query='mutation { mergeBranch(input: {}) { clientMutationId } }'",
    "gh api graphql --raw-field=query='mutation { enqueuePullRequest(input: {}) { clientMutationId } }'",
    "gh api graphql -f query='mutation { enablePullRequestAutoMerge(input: {pullRequestId: 1}) { actor { login } } }'",
    "cd x && git reset --hard", "true; git stash drop",
    "sudo git clean -f", "GIT_DIR=x git reset --hard", "bash -c 'git reset --hard'", 'bash -lc "cd a && git clean -f"',
    "echo $(git stash drop)", 'echo "$(git stash drop)"', "/usr/bin/git reset --hard", "git status\ngit reset --hard",
    "git \\\n reset --hard", "if true; then git reset --hard; fi", "(git reset --hard)", 'eval "git reset --hard"',
    'git commit -F - <<EOF\ntext\nEOF\ngit reset --hard',
    "sudo -u ana git reset --hard", "sudo -uroot git reset --hard", "sudo -nu ana git reset --hard",
    "sudo --user ana git reset --hard", "/usr/bin/sudo git reset --hard", "env -u X git reset --hard",
    "env -i A=1 git reset --hard", "echo main | xargs -n 1 git branch -D", "timeout 60 git push --force",
    "timeout -k 5 60 git reset --hard", "timeout -sKILL 60 git reset --hard", "timeout --signal=INT 1m gh pr merge 3",
    "sudo timeout 60 git reset --hard", "nice -n 5 git reset --hard", "nice git stash drop",
    "stdbuf -oL git reset --hard", "stdbuf -o L git reset --hard", "setsid git reset --hard",
    "timeout 60 bash -c 'git reset --hard'",
    "mise exec -- git reset --hard", "mise x node@24 -- git push --force", "mise -C sub exec -- gh pr merge 3",
    "timeout 60 mise exec -- sudo git clean -f", "mise exec -- bash -c 'git stash drop'",
    "mise exec -c 'git reset --hard'", "mise x --command 'cd a && git reset --hard'",
    "mise exec --command='git reset --hard'", "mise exec -c'git reset --hard'", "mise exec -c='git reset --hard'",
    "mise exec -c 'git reset --hard' --", "mise --cd sub x -j 2 -- git reset --hard",
    "git config core.hooksPath /tmp/x", "git config --local core.hooksPath ~/hooks", "git config core.hooksPath ''",
    "git config core.hooksPath ../other", "git config set core.hooksPath /tmp/x", "git config core.hooksPath $HOME/x",
    "git config core.hooksPath /dev/null", "git config core.hooksPath a/../../x",
    "git config core.hooksPath 2>/dev/null /tmp/x", "git config core.hooksPath /tmp/x 2> /dev/null",
    "git config 2>/dev/null unset core.hooksPath", 'git config core.hooksPath "$PWD/.githooks"',
    "FOO=/tmp/timeout git reset --hard", "echo main | xargs --max-lines git branch -D",
    "until git push --force; do sleep 5; done", "while ! git push --force; do sleep 5; done",
    "if false; then ls; elif git reset --hard; then ls; fi",
]
ALLOWED = [
    "git push", "git push -u origin feat/x", "git push -n", "git status", "git commit -m 'never git push --force'",
    'git commit -m "docs: explain git reset --hard"', 'git commit -m "-n"', "git commit -am 'fix: new name'",
    "git checkout main", "git checkout -b feat/x", "git switch -c feat/x", "git restore --staged a.txt",
    "git reset --soft HEAD~1", "git reset a.txt", "git clean -n", "git clean -nfd", "git branch -d merged",
    "git stash", "git stash pop", "git stash list", "git config core.hooksPath .githooks", "gh pr create --fill",
    "gh pr view 3", "gh pr -R a/b view 3", "gh api repos/a/b/pulls/3", "gh api repos/a/b/branches/merge-notes",
    "gh api repos/a/b/pulls/3/merge", "gh api -X PATCH repos/a/b -f description=x",
    "gh api graphql -f query='query($q: String!) { search(query: $q) { x } }' -f q='mergePullRequest'",
    'gh pr create --body "don\'t run \\`git stash drop\\`, it\'s bad"',
    """gh pr create --body "use '\\$(git stash drop)' here\"""", "echo $(( (1 + 2) * 3 ))",
    "echo '$(git reset --hard)'", """echo "a" '$(git reset --hard)' "b\"""",
    "gh api repos/a/b/issues -f title=x -f body='about mergePullRequest'",
    "gh api repos/a/b/issues/3/comments -f body='see /pulls/3/merge'", "gh api -X DELETE repos/a/b/issues/3/labels/x",
    "gh pr create --title 'fix: merge' --body merge", "grep -rn 'git reset --hard' docs", 'echo "git stash drop"',
    "ls -la", "npm test",
    "mise exec -- git status", "mise exec -- make check", "mise exec -c 'git status'", "mise install", "mise exec",
    "mise run clean -- git reset --hard", "mise run exec -- git reset --hard", "mise run note -c 'git reset --hard'",
    """mise run commit -- -c "don't stop\"""", "bash run.sh --command 'git reset --hard'", "timeout 60 git push",
    "timeout 60 npm test", "sudo -u ana git status", "env -u X git status", "nice -n 5 make",
    "timeout 60 git commit -m 'never git reset --hard'", "timeout --help", "sudo -l", "xargs -n 1 echo",
    "git config core.hooksPath", "git config --get core.hooksPath", "git config get core.hooksPath",
    "git config core.hooksPath templates/githooks", "git config --local core.hooksPath .husky/_",
    "git config set core.hooksPath ./.githooks", "git config core.hooksPath 2>/dev/null",
    "git config core.hooksPath 2> /dev/null", "git config --get core.hooksPath >/tmp/x 2>&1",
    "git config --get core.hooksPath # check the setting", "git config core.hooksPath node_modules/@acme/hooks",
    "git config core.hooksPath 'git hooks'", "until git push; do sleep 5; done",
    "git log --oneline | head -5", "git worktree remove ../x",
    'git commit -m "$(cat <<\'EOF\'\nfix: explain it\n\nNever run git push --force; it\'s unsafe\nEOF\n)"',
]
SHAPES = {
    "claude-codex-kiro": lambda c: {"tool_name": "Bash", "tool_input": {"command": c}},
    "grok-terminal": lambda c: {"toolName": "Bash", "toolInput": {"command": c}},
    "cursor": lambda c: {"command": c, "cwd": "/x", "sandbox": False},
    "antigravity": lambda c: {"toolCall": {"name": "run_command", "args": {"CommandLine": c}}},
}


def run(text):
    return subprocess.run([sys.executable, str(GUARD)], input=text, capture_output=True, text=True, timeout=10)


def is_blocked(shape, result):
    if shape == "antigravity":
        assert result.returncode == 0, "Antigravity ignores a hook that exits with another code"
        return json.loads(result.stdout).get("decision") == "deny"
    assert result.returncode in (0, 2)
    return result.returncode == 2


class GitGuard(unittest.TestCase):
    def check_all(self, commands, expected):
        for shape, build in SHAPES.items():
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda c: run(json.dumps(build(c))), commands))
            for command, result in zip(commands, results):
                with self.subTest(shape=shape, command=command):
                    self.assertEqual(is_blocked(shape, result), expected)
                    # Blocked for what it does, and not because the guard failed to read it.
                    self.assertNotIn("could not read", result.stdout + result.stderr)

    def test_blocks_destructive_commands(self):
        self.check_all(BLOCKED, True)

    def test_allows_everything_else(self):
        self.check_all(ALLOWED, False)

    def test_ignores_other_tools(self):
        self.assertEqual(run('{"tool_name": "Write", "tool_input": {"file_path": "a"}}').returncode, 0)

    def test_blocks_when_it_cannot_read_the_input(self):
        self.assertEqual(run("not json").returncode, 2)
        for command in ("git 'open quote", "gh api repos/a/b/pulls/3/merge --input 'open", "gh api repos/a/b -X"):
            self.assertEqual(run(json.dumps(SHAPES["cursor"](command))).returncode, 2, command)
        self.assertTrue(is_blocked("antigravity", run('{"toolCall": broken')))
        self.assertTrue(is_blocked("antigravity", run(json.dumps(SHAPES["antigravity"]("gh api repos/a/b -X")))))

    def test_claude_code_finds_the_script_from_any_folder(self):
        hook = json.loads((GUARD.parents[1] / "assets/claude-code.json").read_text(encoding="utf-8"))
        command = hook["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        with tempfile.TemporaryDirectory() as folder:
            project, outside = pathlib.Path(folder, "my project"), pathlib.Path(folder, "outside")
            scripts = project / ".agents/skills/git-guard/scripts"
            for path in (scripts, project / "sub", outside):
                path.mkdir(parents=True)
            shutil.copy(GUARD, scripts)
            bare = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR" and not k.startswith("GIT_")}
            # A push from a worktree sets GIT_DIR, and with it this would change the real repo.
            subprocess.run(["git", "init", "-q", project], check=True, env=bare)
            claude = {**bare, "CLAUDE_PROJECT_DIR": str(project)}
            # Without the variable, as in another agent that reads this file, the repo is still found from inside it.
            for cwd, env in ((outside, claude), (project / "sub", claude), (project / "sub", bare)):
                for typed, code in (("ls", 0), ("git reset --hard", 2)):
                    with self.subTest(cwd=cwd.name, command=typed, variable="CLAUDE_PROJECT_DIR" in env):
                        event = json.dumps({"tool_name": "Bash", "tool_input": {"command": typed}})
                        result = subprocess.run(["bash", "-c", command], input=event, cwd=cwd, env=env,
                                                capture_output=True, text=True)
                        self.assertEqual(result.returncode, code, result.stderr)
                        self.assertEqual("Blocked by git-guard" in result.stderr, code == 2)


if __name__ == "__main__":
    unittest.main()
