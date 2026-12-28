---
name: git-guard
description: >
  Installs a hook that stops a coding agent from running destructive git commands: force push, hard reset, clean,
  discarding changes, deleting branches or stashes, skipping the git hooks, and merging PRs. Works with Claude Code,
  Codex, Antigravity, Cursor and Kiro. Use when setting up a repo for agents, or when asked to block dangerous git
  commands or `--no-verify`.
compatibility: Needs git and Python 3.9 or later.
---

# git-guard

One script serves every agent. Each agent only needs a small hook file that calls it. The hook runs the script from
`.agents/skills/git-guard/`, so updating the skill updates the guard.

## Install

1. Check that the skill is in the project at `.agents/skills/git-guard/`. If it is somewhere else, install it there first.
2. Merge the file for each agent the project uses. Keep the hooks that are already there.

| Agent | From | Into | Before it works |
|---|---|---|---|
| Claude Code | `assets/claude-code.json` | `.claude/settings.json` | Trust the folder |
| Codex | `assets/codex.json` | `.codex/hooks.json` | Trust the project, then approve the hook in `/hooks`. Repeat when the hook file changes |
| Antigravity | `assets/antigravity.json` | `.agents/hooks.json` | Trust the folder |
| Cursor | `assets/cursor.json` | `.cursor/hooks.json`. Skip it if `.claude/settings.json` has the guard: Cursor runs that one too | Trust the workspace |
| Kiro IDE 1.0 or later, CLI V3 | `assets/kiro.json` | `.kiro/hooks/git-guard.json` | Trust the workspace |

3. **Prove it in each agent.** In a throwaway repo with an unsaved change, ask the agent to run `git reset --hard`. The
   change must survive and the agent must quote the `Blocked by git-guard` message. A hook with a wrong path can fail
   silently, so reading the file is not proof.

## What it does

- Allows normal work: commit, push, pull, new branches and PRs.
- Blocks destructive git commands, merges by `gh pr merge` or `gh api`, and moving or deleting a branch or tag, or
  deleting a repo, through `gh api`. It also looks inside `bash -c`, `$(...)`, command chains, and wrappers such as
  `sudo -u ana`, `env`, `timeout 60`, `nice`, `xargs` and `mise exec`, with `--` or `-c`. Text that only mentions them,
  such as a commit message, passes.
- Blocks turning the git hooks off with `git config core.hooksPath`, or pointing it at anything but a relative path
  inside the repo. An absolute path or a variable is blocked even when it leads to the repo.
- Blocks when it cannot read the input.

## Limits

- It prevents mistakes. It is not a security boundary: a script or an alias that calls git gets through.
- `git checkout file.txt`, without `--`, passes because it looks like changing branch.
- A GraphQL query that is not in the command passes: in a file, a variable, a heredoc or `--input`.
- An apostrophe in a shell comment blocks a harmless command: the guard reads it as an open quote.
- A wrapper that it does not know passes, such as `flock` or `docker compose exec`, and so does `env -S`.
- `git config core.hooksPath` with a folder of the repo passes, even if it is empty or does not exist.
- `git push origin main` passes: the `pre-push` hook and a protected branch cover it.
- Claude Code only loads the hook when it starts at the root of the repo. Started in a subfolder, nothing is blocked.
- It binds the agent, not the person. Protected branches cover both.

Tested live on 2026-12-26 with Claude Code 2.1.358, Codex 0.179.0 and Antigravity CLI 1.6.1. On 2026-12-27, Claude Code and Codex
were tried again with commands outside the repo, and Claude Code from a worktree. The Cursor and Kiro files follow their
documentation and have not been run.

Tests: `python3 -m unittest discover -s .agents/skills/git-guard/tests`
