#!/usr/bin/env python3
"""Block destructive git commands before a coding agent runs them.

One script for every agent. It reads the hook's JSON from stdin, finds the shell command and answers in the format
that agent expects:

  Claude Code, Codex, Kiro   tool_input.command          exit 2, reason on stderr
  Cursor desktop             command                     exit 2, reason on stderr
  Grok Build terminal        toolInput.command           exit 2, reason on stderr
  Antigravity                toolCall.args.CommandLine   exit 0, {"decision": "deny"} on stdout

Antigravity lets the command run when a hook exits with any other code, so it needs its own answer.
If the input cannot be read, the command is blocked. This prevents mistakes; it is not a security boundary.
"""

import argparse
import json
import re
import shlex
import sys

ASK = "Ask the person to run it."
SHELLS = {"bash", "sh", "zsh", "dash"}
# Words that run the command after them, each with its options that take the next word as their value.
WRAPPERS = {
    **dict.fromkeys(("command", "nohup", "setsid", "if", "elif", "then", "else", "while", "until", "do", "!", "{"),
                    ()),
    "sudo": ("-C", "-D", "-R", "-T", "-U", "-g", "-h", "-p", "-r", "-t", "-u", "--chdir", "--close-from", "--chroot",
             "--command-timeout", "--other-user", "--group", "--host", "--prompt", "--role", "--type", "--user"),
    "env": ("-C", "-a", "-f", "-u", "--argv0", "--chdir", "--file", "--unset"),
    "exec": ("-a",),
    "nice": ("-n", "--adjustment"),
    "stdbuf": ("-e", "-i", "-o", "--error", "--input", "--output"),
    "time": ("-f", "-o", "--format", "--output"),
    "timeout": ("-k", "-s", "--kill-after", "--signal"),
    "xargs": ("-E", "-I", "-L", "-P", "-a", "-d", "-n", "-s", "--arg-file", "--delimiter", "--max-args",
              "--max-chars", "--max-procs", "--process-slot-var"),
}
MISE_OPTIONS_WITH_VALUE = ("-C", "-E", "-j", "--cd", "--env", "--jobs")
MISE_EXEC = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
MISE_EXEC.add_argument("-c", "--command")
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
VERIFIED_COMMANDS = {"commit", "push", "merge", "rebase", "cherry-pick", "revert", "am", "pull"}

GRAPHQL_MERGE = re.compile(
    r"\b(mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest|mergeBranch|updateRefs?|deleteRef)\b"
)
GH_API = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
GH_API.add_argument("endpoint", nargs="?", default="")
GH_API.add_argument("-X", "--method")
GH_API.add_argument("-f", "--raw-field", "-F", "--field", dest="field", action="append", default=[])
GH_API.add_argument("--input")
for option in ("-H --header", "-q --jq", "-t --template", "-p --preview", "--hostname", "--cache"):
    GH_API.add_argument(*option.split(), dest="ignored")


def skip(text, i, end):
    """Return where the text that starts at i ends: at `end`, outside quotes, escapes and nested $(...)."""
    while i < len(text) and text[i] != end:
        if text[i] == "\\":
            i += 1
        elif text[i] == "'" and end != '"':
            i = skip_single(text, i)
        elif text[i] == '"':
            i = skip(text, i + 1, '"')
        elif text[i] == "(" and (end != '"' or text[i - 1] == "$"):
            i = skip(text, i + 1, ")")
        i += 1
    return i


def skip_single(text, i):
    end = text.find("'", i + 1)
    return len(text) if end < 0 else end


def unescape(text):
    """Leave the text as the inner shell gets it: the outer one takes the backslash from \\$ and \\`."""
    return re.sub(r"\\([$`])", r"\1", text)


def substitutions(text):
    """Yield what the shell runs inside $(...) and backticks. Single quotes stop both, but not within double quotes."""
    i, double = 0, False
    while i < len(text):
        if text[i] == "\\":
            i += 1
        elif text[i] == '"':
            double = not double
        elif text[i] == "'" and not double:
            i = skip_single(text, i)
        elif text.startswith("$(", i):
            start, i = i + 2, skip(text, i + 2, ")")
            yield text[start:i]
        elif text[i] == "`":
            start = i + 1
            i = start + len(re.match(r"(?:\\.|[^`\\])*", text[start:], re.S)[0])
            yield unescape(text[start:i])
        i += 1


def split_commands(text):
    """Yield each simple command as a list of words, looking inside $(...), backticks and `bash -c`."""
    text = text.replace("\\\n", " ")
    text = re.sub(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?\n\s*\2(?=\n|\)|$)", r"\3", text, flags=re.S)
    for inner in substitutions(text):
        yield from split_commands(inner)
    lexer = shlex.shlex(text.replace("\n", " ; "), posix=True, punctuation_chars=";&|()")
    lexer.whitespace_split = True
    lexer.commenters = ""
    words = []
    for token in lexer:
        if token and set(token) <= set(";&|()"):
            yield words
            words = []
        else:
            words.append(token)
    yield words


def takes_next_word(option, with_value):
    """Say if the value of this option is the next word: in `-nu ana` it is, in `-uana` and `--user=ana` it is not."""
    if option.startswith("--"):
        return option in with_value
    found = [i for i, letter in enumerate(option) if f"-{letter}" in with_value]
    return bool(found) and found[0] == len(option) - 1


def mise_command(words):
    """Return the command that `mise exec` runs, or None for any other subcommand."""
    rest = words[1:]
    while rest and rest[0].startswith("-"):
        rest = rest[2 if takes_next_word(rest[0], MISE_OPTIONS_WITH_VALUE) else 1:]
    if not rest or rest[0] not in {"exec", "x"}:
        return None
    end = rest.index("--") if "--" in rest else len(rest)
    text = MISE_EXEC.parse_known_args(rest[1:end])[0].command
    return rest[end + 1:] if text is None else ["sh", "-c", text]


def strip_prefix(words):
    """Drop variable assignments and wrappers such as sudo, with their options, so the program comes first."""
    while words:
        name = words[0].rsplit("/", 1)[-1]
        if re.match(r"^\w+=", words[0]):
            words = words[1:]
        elif name in WRAPPERS:
            words = words[1:]
            while words and words[0].startswith("-"):
                words = words[2 if takes_next_word(words[0], WRAPPERS[name]) else 1:]
            if name == "timeout":
                words = words[1:]  # the time limit
        elif name == "mise":
            inner = mise_command(words)
            if inner is None:
                break
            words = inner
        else:
            break
    return words


def has_flag(args, short="", *long):
    for arg in args:
        if arg == "--":
            return False
        if arg.split("=")[0] in long:
            return True
        if short and re.match(r"^-[A-Za-z]+$", arg) and short in arg:
            return True
    return False


def only_arguments(args):
    """Drop `2>/dev/null`, `> file` and a comment at the end, which the program does not get."""
    kept, skip_next = [], False
    for arg in args:
        if arg.startswith("#"):
            break
        redirection = re.match(r"^\d*(?:>>?|<)(.*)$", arg)
        if not redirection and not skip_next:
            kept.append(arg)
        skip_next = bool(redirection) and not redirection[1]
    return kept


def check_git(words):
    rest = words[1:]
    while rest and rest[0].startswith("-"):
        takes_value = rest[0] in GIT_OPTIONS_WITH_VALUE
        if takes_value and len(rest) > 1 and rest[1].lower().startswith("core.hookspath"):
            return "it turns the git hooks off"
        rest = rest[2 if takes_value else 1:]
    if not rest:
        return None
    sub, args = rest[0], rest[1:]
    first = args[0] if args else ""

    if sub in VERIFIED_COMMANDS and has_flag(args, "", "--no-verify"):
        return "it skips the git hooks"
    if sub == "commit":
        # Only a flag group before any value: `-nm msg` skips the hooks, `-m "-n"` does not.
        for arg in args:
            if re.match(r"^-[aeqsvpz]*n", arg):
                return "it skips the git hooks"
            if re.match(r"^-[a-zA-Z]*[mFCc]$", arg) or not arg.startswith("-"):
                break
    if sub == "config":
        args = only_arguments(args)
        keys = [i for i, arg in enumerate(args) if arg.lower() == "core.hookspath"]
        if keys and (has_flag(args, "", "--unset", "--unset-all") or args[0] == "unset"):
            return "it turns the git hooks off"
        # Without a value, it only reads the setting. The guard does not know where the repo is: only a relative path
        # is sure to stay inside.
        value = args[keys[0] + 1] if keys and len(args) > keys[0] + 1 else None
        if value is not None and (not value or re.search(r"^[/~]|[$`]", value) or ".." in value.split("/")):
            return "the git hooks could come from outside the repo; use a path relative to its root"
    if sub == "push":
        if has_flag(args, "f", "--force", "--force-with-lease", "--mirror", "--prune"):
            return "it rewrites or deletes remote history"
        if has_flag(args, "d", "--delete") or any(re.match(r"^[+:].", a) for a in args):
            return "it rewrites or deletes remote history"
    if sub == "reset" and has_flag(args, "", "--hard"):
        return "it discards uncommitted work"
    if sub == "clean" and has_flag(args, "f", "--force") and not has_flag(args, "n", "--dry-run"):
        return "it deletes untracked files"
    if sub == "branch":
        if has_flag(args, "D") or (has_flag(args, "d", "--delete") and has_flag(args, "f", "--force")):
            return "it deletes a branch without checking that it is merged"
    if sub == "checkout" and ("--" in args or "." in args or has_flag(args, "f", "--force")):
        return "it discards uncommitted work"
    if sub == "switch" and has_flag(args, "f", "--force", "--discard-changes"):
        return "it discards uncommitted work"
    if sub == "restore" and (has_flag(args, "W", "--worktree") or not has_flag(args, "S", "--staged")):
        return "it discards uncommitted work"
    if sub == "stash" and first in {"drop", "clear"}:
        return "it deletes stashed work"
    if sub == "worktree" and first == "remove" and has_flag(args, "f", "--force"):
        return "it deletes a worktree with uncommitted work"
    if sub in {"filter-branch", "filter-repo"} or (sub == "reflog" and first in {"expire", "delete"}):
        return "it rewrites or deletes local history"
    if sub == "update-ref" and has_flag(args, "d", "--delete"):
        return "it deletes a reference"
    return None


def check_gh_api(args):
    call = GH_API.parse_known_args(args)[0]
    method = (call.method or ("POST" if call.field or call.input else "GET")).upper()
    path = call.endpoint.split("?")[0].strip("/")
    if path == "graphql":
        return any(GRAPHQL_MERGE.search(field) for field in call.field if field.startswith("query="))
    if method == "GET":
        return False
    if re.search(r"/pulls/[^/]+/merge$|/merges$", path):
        return True
    if re.search(r"/git/refs/", path):
        return method in {"PATCH", "DELETE"}
    return method == "DELETE" and re.search(r"^repos/[^/]+/[^/]+$", path)


def check_gh(words):
    # `gh pr -R owner/repo merge 3` is also a merge: leave the repo out before reading the subcommand.
    args = []
    skip = False
    for word in words[1:]:
        if not skip and not word.startswith(("-R", "--repo")):
            args.append(word)
        skip = not skip and word in {"-R", "--repo"}
    merges = args[:1] == ["api"] and check_gh_api(args[1:])
    if merges or args[:2] in (["pr", "merge"], ["repo", "delete"], ["release", "delete"]):
        return "merging and deleting need the person's approval"
    return None


def check(command):
    """Return why the command is blocked, or None."""
    for words in split_commands(command):
        words = strip_prefix(words)
        if not words:
            continue
        program = words[0].rsplit("/", 1)[-1]
        reason = None
        if program == "git":
            reason = check_git(words)
        elif program == "gh":
            reason = check_gh(words)
        elif program in SHELLS:
            for i, word in enumerate(words[1:], 1):
                if re.match(r"^-[a-z]*c$", word) and i + 1 < len(words):
                    reason = check(unescape(words[i + 1]))
                    break
        elif program == "eval":
            reason = check(unescape(" ".join(words[1:])))
        if reason:
            return reason
    return None


def find_command(event):
    """Return (command, is_antigravity). The command is None when the event is not a shell call."""
    if "toolCall" in event:
        return (event["toolCall"].get("args") or {}).get("CommandLine"), True
    tool_input = event.get("tool_input", event.get("toolInput"))
    if isinstance(tool_input, dict):
        return tool_input.get("command"), False
    return event.get("command"), False


def main():
    raw = sys.stdin.read()
    antigravity = '"toolCall"' in raw
    try:
        command, antigravity = find_command(json.loads(raw))
        if isinstance(command, list):
            command = shlex.join(command)
        reason = check(command) if command else None
    # Any failure blocks: some agents run the command when a hook crashes. argparse fails with SystemExit.
    except (Exception, SystemExit) as error:
        reason = f"the guard could not read it ({type(error).__name__})"
    if not reason:
        if antigravity:
            print("{}")
        return 0
    message = f"Blocked by git-guard: {reason}. {ASK}"
    if antigravity:
        print(json.dumps({"decision": "deny", "reason": message}))
        return 0
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
