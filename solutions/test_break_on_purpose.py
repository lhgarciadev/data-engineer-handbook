from pathlib import Path

import pytest
from break_on_purpose import main

CODE = "def total(values):\n    return sum(v for v in values if v is not None)\n"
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


def mistakes(repo: Path, *edits: tuple[str, str]) -> Path:
    path = repo.parent / "mistakes.toml"
    path.write_text(
        'tests = "solutions/test_total.py"\n'
        + "".join(
            f"[[mistake]]\nname = 'mistake {n}'\nfile = 'solutions/total.py'\nedits = [['{old}', '{new}']]\n"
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
    )
    assert main(plan, repo) == 1
    lines = capsys.readouterr().out.splitlines()
    assert [line[:12].strip() for line in lines[:4]] == ["caught", "MISSED", "DOES NOT RUN", "DOES NOT RUN"]
    assert (repo / "solutions/total.py").read_text() == CODE


def test_every_mistake_caught_is_a_success(repo: Path) -> None:
    assert main(mistakes(repo, ("sum(", "max(")), repo) == 0


def test_it_stops_if_the_tests_already_fail(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "solutions/test_total.py").write_text(TEST.format(expected=4))
    assert main(mistakes(repo, ("sum(", "max(")), repo) == 2
    assert "caught" not in capsys.readouterr().out


@pytest.mark.parametrize("old", ["not in the file", "v "])
def test_a_text_that_does_not_appear_once_is_refused(repo: Path, old: str) -> None:
    with pytest.raises(SystemExit, match="and not once"):
        main(mistakes(repo, (old, "x")), repo)
