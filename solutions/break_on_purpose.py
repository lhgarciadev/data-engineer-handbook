"""Break the code in copies, one mistake at a time, to see if a test notices each one.

Usage: make break LIST=mistakes.toml

    tests = "solutions/2-fact-data-modeling/tests/test_hosts_cumulated.py"

    [[mistake]]
    name = "only events with a user"
    file = "solutions/2-fact-data-modeling/load_hosts_cumulated.sql"
    edits = [['''the text to replace, which appears once''', '''the mistake''']]

DOES NOT RUN proves nothing: correct the mistake and try again. The copies go to a new temporary folder, and nothing is
deleted. The list is not kept in the repo: its texts stop matching when the code changes.

Each copy stops at its first failure, so a later error is not seen.

Run one list at a time. It already tests four copies at once, and with Spark, eight were too many: the computer refused
to start more processes, and the run never ended.
"""

import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import psycopg

REPO = Path(__file__).parents[1]
# A test that fails for one of these says nothing: the code does not run. Postgres gives the class 42 to every error of
# invalid SQL, and Spark has two of its own. A TypeError is not here: it can be the right way to notice a null.
INVALID_SQL = [
    name for name, error in vars(psycopg.errors).items() if str(getattr(error, "sqlstate", "")).startswith("42")
]
INVALID_SPARK = ["AnalysisException", "ParseException"]
INVALID_PYTHON = ["SyntaxError", "IndentationError", "NameError", "ImportError", "ModuleNotFoundError"]
DOES_NOT_RUN = re.compile(rf"\b({'|'.join([*INVALID_SQL, *INVALID_SPARK, *INVALID_PYTHON, 'OperationalError'])})\b")


def broken_text(repo: Path, mistake: dict[str, Any]) -> str:
    """The file with the mistake. Each text must appear once, or the mistake could be another one."""
    path = (repo / mistake["file"]).resolve()
    # The course folder is a link in the copies: a mistake there would change the real file.
    if not path.is_relative_to((repo / "solutions").resolve()):
        raise SystemExit(f"{mistake['name']}: {mistake['file']} is not in solutions/")
    text: str = path.read_text()
    for old, new in mistake["edits"]:
        if text.count(old) != 1:
            raise SystemExit(f"{mistake['name']}: this text appears {text.count(old)} times, and not once:\n{old}")
        text = text.replace(old, new)
    return text


def run_tests(repo: Path, tests: str, copy: Path, file: str = "", text: str = "") -> tuple[int, str]:
    """Run the tests in a copy, with the text of one file changed."""
    copy.mkdir()
    shutil.copy(repo / "pyproject.toml", copy)
    shutil.copytree(repo / "solutions", copy / "solutions", ignore=shutil.ignore_patterns("__pycache__"))
    (copy / "intermediate-bootcamp").symlink_to(repo / "intermediate-bootcamp")
    if file:
        (copy / file).write_text(text)
    # -x: one failed test is enough to notice a mistake.
    command = [sys.executable, "-m", "pytest", "-q", "-x", "--tb=line", "-p", "no:cacheprovider", tests]
    result = subprocess.run(command, cwd=copy, capture_output=True, text=True)
    return result.returncode, result.stdout + result.stderr


def main(mistakes_file: Path, repo: Path = REPO) -> int:
    plan = tomllib.loads(mistakes_file.read_text())
    texts = [broken_text(repo, mistake) for mistake in plan["mistake"]]
    work = Path(tempfile.mkdtemp(prefix="break-"))

    # First without any mistake: a test that already fails would make every mistake look caught.
    code, output = run_tests(repo, plan["tests"], work / "none")
    if code != 0:
        print(output)
        print("The tests must pass before breaking the code.")
        return 2

    def result_of(number: int) -> str:
        mistake = plan["mistake"][number]
        code, output = run_tests(repo, plan["tests"], work / str(number), mistake["file"], texts[number])
        if code == 0:
            return "MISSED"
        # 1 is a failed test. Any other code is pytest itself, which could not run them. With -x and several files, it also
        # gives 1 when it cannot import one.
        invalid = code != 1 or "ERROR collecting" in output or DOES_NOT_RUN.search(output)
        return "DOES NOT RUN" if invalid else "caught"

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(result_of, range(len(texts))))
    for result, mistake in zip(results, plan["mistake"], strict=True):
        print(f"{result:<12} {mistake['name']}")
    print(f"{results.count('caught')} of {len(results)} caught. The copies are in {work}")
    return 0 if set(results) == {"caught"} else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: make break LIST=mistakes.toml")
    sys.exit(main(Path(sys.argv[1])))
