"""game_details without repeated rows, on the 73 games that have them: the rest of the table has none."""

from collections.abc import Callable

import psycopg
import pytest

GAME = 22000070
OKAFOR, WILLIAMS, TATUM = 1626143, 1629684, 1628369


@pytest.fixture
def deduped(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The loaded table, on a copy that hides the course table."""
    return load_once(
        """
        CREATE TABLE game_details AS SELECT * FROM public.game_details WHERE game_id IN (
            SELECT game_id FROM public.game_details GROUP BY game_id, player_id HAVING count(*) > 1
        )
        """,
        "game_details_deduped.sql",
        "load_game_details_deduped.sql",
        "CALL load_game_details_deduped()",
    )


def contents(connection: psycopg.Connection) -> list[tuple]:
    return connection.execute("SELECT d::text FROM game_details_deduped AS d ORDER BY 1").fetchall()


def test_every_player_of_a_game_has_one_row(deduped: psycopg.Connection) -> None:
    source = deduped.execute("SELECT count(*), count(DISTINCT (game_id, player_id)) FROM game_details").fetchone()
    rows = deduped.execute("SELECT count(*), count(DISTINCT (game_id, player_id)) FROM game_details_deduped").fetchone()
    assert source is not None and source[0] - source[1] == 289
    assert rows == (source[1], source[1])


def test_only_the_seven_contradictions_lose_a_different_row(deduped: psycopg.Connection) -> None:
    """Everything else that is not in the result is an exact copy, without counting the spaces of the comment.

    It compares by column name, so it also fails if the insert, which goes by position, swaps two columns.
    """
    lost = deduped.execute(
        """
        SELECT game_id, count(*) FROM (
            SELECT game_id, to_jsonb(s) || jsonb_build_object('comment', rtrim(comment)) FROM game_details AS s
            EXCEPT
            SELECT game_id, to_jsonb(d) FROM game_details_deduped AS d
        ) AS x GROUP BY game_id
        """
    ).fetchall()
    assert lost == [(GAME, 7)]


def test_the_rows_kept_give_the_rebounds_of_games(deduped: psycopg.Connection) -> None:
    """With the rejected row of Grant Williams, Boston has 44. The other rejected rows do not change the totals."""
    rows = deduped.execute(
        """
        SELECT team_abbreviation, sum(reb), max(CASE WHEN team_id = home_team_id THEN reb_home ELSE reb_away END)
        FROM game_details_deduped INNER JOIN games USING (game_id)
        WHERE game_id = %s GROUP BY team_abbreviation ORDER BY 1
        """,
        [GAME],
    ).fetchall()
    assert rows == [("BOS", 45, 45), ("DET", 48, 48)]


def test_each_contradiction_keeps_the_row_of_the_complete_list(deduped: psycopg.Connection) -> None:
    rows = deduped.execute(
        """
        SELECT player_name, comment, fga, reb, blk FROM game_details_deduped
        WHERE game_id = %s AND player_id IN (1626143, 1627759, 1629684, 1630165, 1630191, 1630202, 203924) ORDER BY 1
        """,
        [GAME],
    ).fetchall()
    assert rows == [
        ("Grant Williams", None, 7, 5, 0),
        ("Isaiah Stewart", None, 5, 5, 0),
        ("Jahlil Okafor", "DNP - Injury/Illness", None, None, None),
        ("Jaylen Brown", None, 20, 9, 2),
        ("Jerami Grant", None, 24, 4, 0),
        ("Killian Hayes", None, 5, 1, 0),
        ("Payton Pritchard", None, 3, 0, 1),
    ]


def test_a_rerun_replaces_the_table(deduped: psycopg.Connection) -> None:
    before = contents(deduped)
    deduped.execute("UPDATE game_details_deduped SET pts = 99")
    deduped.execute("INSERT INTO game_details_deduped (game_id, player_id) VALUES (0, 0)")  # not in the source
    deduped.execute("CALL load_game_details_deduped()")
    assert contents(deduped) == before


def test_a_new_contradiction_fails(deduped: psycopg.Connection) -> None:
    deduped.execute(
        """
        INSERT INTO game_details SELECT (jsonb_populate_record(s, '{"pts": 99}')).* FROM game_details AS s
        WHERE game_id = %s AND player_id = %s
        """,
        [GAME, TATUM],
    )
    with pytest.raises(psycopg.errors.UniqueViolation), deduped.transaction():
        deduped.execute("CALL load_game_details_deduped()")


def test_a_player_in_two_teams_of_a_game_fails(deduped: psycopg.Connection) -> None:
    deduped.execute(
        """
        INSERT INTO game_details SELECT (jsonb_populate_record(s, '{"team_id": 1}')).* FROM game_details AS s
        WHERE game_id = %s AND player_id = %s
        """,
        [GAME, TATUM],
    )
    with pytest.raises(psycopg.errors.UniqueViolation), deduped.transaction():
        deduped.execute("CALL load_game_details_deduped()")


def test_a_rejected_row_without_its_pair_fails(deduped: psycopg.Connection) -> None:
    """If the source is corrected and only that row stays, the player must not disappear."""
    deduped.execute("DELETE FROM game_details WHERE game_id = %s AND player_id = %s AND fga = 7", [GAME, WILLIAMS])
    with pytest.raises(psycopg.errors.RaiseException, match="has no row left"), deduped.transaction():
        deduped.execute("CALL load_game_details_deduped()")


@pytest.mark.parametrize("column", ["game_id", "player_id"])
def test_a_null_in_the_key_fails(deduped: psycopg.Connection, column: str) -> None:
    deduped.execute(f"UPDATE game_details SET {column} = NULL WHERE player_id = %s", [OKAFOR])
    with pytest.raises(psycopg.errors.NotNullViolation), deduped.transaction():
        deduped.execute("CALL load_game_details_deduped()")


def test_an_empty_source_fails(deduped: psycopg.Connection) -> None:
    deduped.execute("DELETE FROM game_details")
    with pytest.raises(psycopg.errors.RaiseException, match="has no rows"), deduped.transaction():
        deduped.execute("CALL load_game_details_deduped()")
