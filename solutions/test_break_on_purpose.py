from pathlib import Path

import pytest
from break_on_purpose import DOES_NOT_RUN, main

CODE = "LIMIT = 9\n\n\ndef total(values):\n    return sum(v for v in values if v is not None)\n"
TEST = "from total import total\n\n\ndef test_total():\n    assert total([1, None, 2]) == {expected}\n"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small repo with one function and its test."""
    folder = tmp_path / "repo/solutions"
    folder.mkdir(parents=True)
    (tmp_path / "repo/intermediate-bootcamp").mkdir()
    (tmp_path / "repo/pyproject.toml").write_text("")
    (folder / "total.py").write_text(CODE)
    (folder / "test_total.py").write_text(TEST.format(expected=3))
    return tmp_path / "repo"


def mistakes(repo: Path, *edits: tuple[str, str], file: str = "solutions/total.py") -> Path:
    path = repo.parent / "mistakes.toml"
    path.write_text(
        'tests = "solutions/test_total.py"\n'
        + "".join(
            f"[[mistake]]\nname = 'mistake {n}'\nfile = '{file}'\nedits = [['{old}', '{new}']]\n"
            for n, (old, new) in enumerate(edits)
        )
    )
    return path


def test_each_mistake_gets_its_result(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plan = mistakes(
        repo,
        ("sum(", "max("),  # 2 and not 3
        ("is not None", "is not None and v < 9"),  # the test has no 9
        ("sum(", "sum(("),
        ("sum(", "add("),
        ("LIMIT = 9", "LIMIT = 9 / 0"),  # pytest cannot even import it
    )
    assert main(plan, repo) == 1
    lines = capsys.readouterr().out.splitlines()
    assert [line[:12].strip() for line in lines[:5]] == ["caught", "MISSED"] + ["DOES NOT RUN"] * 3
    assert (repo / "solutions/total.py").read_text() == CODE


def test_every_mistake_caught_is_a_success(repo: Path) -> None:
    assert main(mistakes(repo, ("sum(", "max(")), repo) == 0


def test_the_first_failure_is_enough(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    other = "\n\ndef test_limit():\n    assert total([1]) == 1, undefined\n"
    (repo / "solutions/test_total.py").write_text(TEST.format(expected=3) + other)
    # The first test fails for the wrong total. The second one would fail for a name that does not exist.
    assert main(mistakes(repo, ("sum(v for v", "sum(v + 1 for v")), repo) == 0
    assert capsys.readouterr().out.startswith("caught")


def test_a_file_that_cannot_be_imported_does_not_run(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # With a folder: with only one file, pytest already gives another code.
    (repo / "solutions/test_total_again.py").write_text(TEST.format(expected=3))
    plan = mistakes(repo, ("LIMIT = 9", "LIMIT = 9 / 0"))
    plan.write_text(plan.read_text().replace("solutions/test_total.py", "solutions"))
    assert main(plan, repo) == 1
    assert capsys.readouterr().out.startswith("DOES NOT RUN")


def test_it_stops_if_the_tests_already_fail(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "solutions/test_total.py").write_text(TEST.format(expected=4))
    assert main(mistakes(repo, ("sum(", "max(")), repo) == 2
    assert "caught" not in capsys.readouterr().out


@pytest.mark.parametrize("old", ["not in the file", "v "])
def test_a_text_that_does_not_appear_once_is_refused(repo: Path, old: str) -> None:
    with pytest.raises(SystemExit, match="and not once"):
        main(mistakes(repo, (old, "x")), repo)


def test_a_mistake_can_have_several_edits(repo: Path) -> None:
    plan = repo.parent / "mistakes.toml"
    # Each edit alone gives the right total.
    plan.write_text("""
tests = "solutions/test_total.py"
[[mistake]]
name = "a limit that leaves out the 2"
file = "solutions/total.py"
edits = [['LIMIT = 9', 'LIMIT = 2'], ['is not None', 'is not None and v < LIMIT']]
""")
    assert main(plan, repo) == 0


@pytest.mark.parametrize("file", ["intermediate-bootcamp/course.py", "solutions/../pyproject.toml", "/etc/hostname"])
def test_only_a_file_of_solutions_can_be_broken(repo: Path, file: str) -> None:
    (repo / "intermediate-bootcamp/course.py").write_text(CODE)
    with pytest.raises(SystemExit, match="is not in solutions/"):
        main(mistakes(repo, ("sum(", "max("), file=file), repo)


@pytest.mark.parametrize(
    "error", ["GroupingError", "AmbiguousColumn", "DatatypeMismatch", "UndefinedColumn", "SyntaxError"]
)
def test_invalid_sql_does_not_run(error: str) -> None:
    assert DOES_NOT_RUN.search(f"load.sql:3: psycopg.errors.{error}: a message")


@pytest.mark.parametrize("error", ["AnalysisException", "ParseException"])
def test_an_invalid_query_of_spark_does_not_run(error: str) -> None:
    assert DOES_NOT_RUN.search(f"job.py:3: pyspark.errors.exceptions.captured.{error}: a message")


@pytest.mark.parametrize("error", ["UniqueViolation", "NotNullViolation", "RaiseException"])
def test_an_error_of_the_data_is_a_result(error: str) -> None:
    assert not DOES_NOT_RUN.search(f"load.sql:3: psycopg.errors.{error}: a message")
