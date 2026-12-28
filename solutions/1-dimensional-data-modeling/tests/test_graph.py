"""The graph of players, teams and games, on 179 real games: the full load takes 16 seconds.

They are the home games of Boston and Portland in 2020 and 2021. They include 19 repeated rows, 978 rows of players
who did not play, and Enes Kanter, who changed his name and was both a rival and a teammate of Jayson Tatum.
"""

from pathlib import Path

import psycopg
import pytest

SOLUTION = Path(__file__).parents[1]
KANTER, TATUM = "202683", "1628369"


@pytest.fixture
def graph(db: psycopg.Connection) -> psycopg.Connection:
    """The loaded graph, on copies that hide the course tables."""
    db.execute(
        """
        CREATE TABLE games AS SELECT * FROM public.games
        WHERE season IN (2020, 2021) AND home_team_id IN (1610612738, 1610612757)
        """
    )
    db.execute(
        "CREATE TABLE game_details AS SELECT * FROM public.game_details WHERE game_id IN (SELECT game_id FROM games)"
    )
    db.execute("CREATE TABLE teams AS SELECT * FROM public.teams")
    for name in ("graph.sql", "load_graph.sql"):
        db.execute((SOLUTION / name).read_text())
    db.execute("CALL load_graph()")
    return db


def contents(connection: psycopg.Connection) -> list[tuple]:
    query = "SELECT v::text FROM vertices AS v UNION ALL SELECT e::text FROM edges AS e ORDER BY 1"
    return connection.execute(query).fetchall()


def test_vertices_are_the_players_who_played_and_every_team_and_game(graph: psycopg.Connection) -> None:
    rows = graph.execute(
        "SELECT vertex_type::text, count(*) FROM vertices GROUP BY vertex_type ORDER BY vertices.vertex_type"
    ).fetchall()
    assert rows == [("player", 571), ("team", 30), ("game", 179)]  # game_details lists 630 players


def test_a_player_with_two_names_is_one_vertex_with_the_latest(graph: psycopg.Connection) -> None:
    row = graph.execute(
        "SELECT properties FROM vertices WHERE identifier = %s AND vertex_type = 'player'", [KANTER]
    ).fetchone()
    assert row == ({"player_name": "Enes Freedom", "games": 44 + 19, "points": 428 + 90},)


def test_the_name_is_the_latest_and_not_the_first_of_the_alphabet(graph: psycopg.Connection) -> None:
    graph.execute("UPDATE game_details SET player_name = 'Zed' WHERE player_name = 'Enes Freedom'")
    graph.execute("CALL load_graph()")
    row = graph.execute(
        "SELECT properties ->> 'player_name' FROM vertices WHERE identifier = %s AND vertex_type = 'player'", [KANTER]
    ).fetchone()
    assert row == ("Zed",)


def test_each_property_has_its_own_value(graph: psycopg.Connection) -> None:
    """One known team, game and player in that game: swapped fields would load without an error."""
    vertices = graph.execute(
        "SELECT properties FROM vertices WHERE identifier IN ('1610612738', '22100020') ORDER BY vertices.vertex_type"
    ).fetchall()
    assert vertices == [
        (
            {
                "abbreviation": "BOS",
                "nickname": "Celtics",
                "city": "Boston",
                "arena": "TD Garden",
                "year_founded": 1946,
            },
        ),
        (
            {
                "date": "2021-10-22",
                "season": 2021,
                "home_team_id": 1610612738,
                "visitor_team_id": 1610612761,
                "home_points": 83,
                "visitor_points": 115,
                "winning_team_id": 1610612761,
            },
        ),
    ]
    edge = graph.execute(
        "SELECT properties FROM edges WHERE subject_identifier = %s AND object_identifier = '22100020'", [TATUM]
    ).fetchone()
    assert edge == ({"start_position": "F", "points": 18, "team_id": 1610612738, "team_abbreviation": "BOS"},)


def test_a_player_has_an_edge_to_each_team(graph: psycopg.Connection) -> None:
    rows = graph.execute(
        """
        SELECT object_identifier, properties FROM edges
        WHERE subject_identifier = %s AND edge_type = 'plays_on' ORDER BY object_identifier
        """,
        [KANTER],
    ).fetchall()
    assert rows == [("1610612738", {"games": 22, "points": 96}), ("1610612757", {"games": 41, "points": 422})]


def test_rivals_and_teammates_are_two_relations(graph: psycopg.Connection) -> None:
    """game_details lists both in 30 games, and both played in 24 of them."""
    rows = graph.execute(
        """
        SELECT edge_type::text, properties FROM edges
        WHERE subject_identifier = %s AND object_identifier = %s ORDER BY edges.edge_type
        """,
        [TATUM, KANTER],
    ).fetchall()
    assert rows == [
        ("plays_against", {"games": 2, "subject_points": 65, "object_points": 14}),
        ("shares_team", {"games": 3 + 19, "subject_points": 56 + 489, "object_points": 6 + 90}),
    ]


def test_every_meeting_is_counted_once(graph: psycopg.Connection) -> None:
    """The meetings follow from how many played for each team: n(n - 1) / 2 in a team, and n * m between two."""
    expected = graph.execute(
        """
        WITH team_sizes AS (
            SELECT game_id, count(DISTINCT player_id) AS n FROM game_details WHERE min IS NOT NULL
            GROUP BY game_id, team_id
        ),
        by_game AS (SELECT sum(n * (n - 1) / 2) AS mates, (sum(n) ^ 2 - sum(n ^ 2)) / 2 AS rivals
            FROM team_sizes GROUP BY game_id)
        SELECT sum(rivals)::integer, sum(mates)::integer FROM by_game
        """
    ).fetchone()
    stored = graph.execute(
        """
        SELECT
            sum((properties ->> 'games')::integer) FILTER (WHERE edge_type = 'plays_against'),
            sum((properties ->> 'games')::integer) FILTER (WHERE edge_type = 'shares_team')
        FROM edges
        """
    ).fetchone()
    assert stored == expected


def test_only_who_played_has_an_edge_to_the_game(graph: psycopg.Connection) -> None:
    rows = graph.execute(
        """
        WITH stored AS (
            SELECT subject_identifier AS player, object_identifier AS game, (properties ->> 'points')::real AS pts
            FROM edges WHERE edge_type = 'plays_in'
        ),
        source AS (SELECT DISTINCT player_id::text, game_id::text, pts FROM game_details WHERE min IS NOT NULL)
        SELECT
            (SELECT count(*) FROM stored) - (SELECT count(*) FROM source),
            (SELECT count(*) FROM (SELECT * FROM source EXCEPT SELECT * FROM stored) AS missing)
        """
    ).fetchone()
    assert rows == (0, 0)


def test_teams_of_a_player_add_up_to_the_player(graph: psycopg.Connection) -> None:
    wrong = graph.execute(
        """
        SELECT count(*)
        FROM vertices AS v
        LEFT JOIN (
            SELECT
                subject_identifier,
                sum((properties ->> 'games')::integer) AS games,
                sum((properties ->> 'points')::real) AS points
            FROM edges WHERE edge_type = 'plays_on' GROUP BY subject_identifier
        ) AS e ON v.identifier = e.subject_identifier
        WHERE v.vertex_type = 'player' AND (
            (v.properties ->> 'games')::integer IS DISTINCT FROM e.games
            OR (v.properties ->> 'points')::real IS DISTINCT FROM e.points
        )
        """
    ).fetchone()
    assert wrong == (0,)


def test_the_winner_has_more_points(graph: psycopg.Connection) -> None:
    wrong = graph.execute(
        """
        SELECT count(*) FROM vertices
        WHERE vertex_type = 'game' AND properties ->> 'winning_team_id' IS DISTINCT FROM
            CASE WHEN (properties ->> 'home_points')::real > (properties ->> 'visitor_points')::real
                THEN properties ->> 'home_team_id' ELSE properties ->> 'visitor_team_id' END
        """
    ).fetchone()
    assert wrong == (0,)


def test_rerun_replaces_the_graph(graph: psycopg.Connection) -> None:
    before = contents(graph)
    graph.execute("UPDATE edges SET properties = '{}'")
    graph.execute("INSERT INTO vertices VALUES ('0', 'player', '{}')")
    graph.execute("CALL load_graph()")
    assert contents(graph) == before


def test_an_edge_needs_its_two_vertices(graph: psycopg.Connection) -> None:
    for subject, target in (("0", KANTER), (KANTER, "0")):
        with pytest.raises(psycopg.errors.ForeignKeyViolation), graph.transaction():
            graph.execute(
                "INSERT INTO edges VALUES (%s, 'player', %s, 'player', 'shares_team', '{}')", [subject, target]
            )


def test_a_repeated_edge_is_refused(graph: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.UniqueViolation):
        graph.execute("INSERT INTO edges SELECT * FROM edges LIMIT 1")


def test_two_versions_of_a_player_in_a_game_are_refused(graph: psycopg.Connection) -> None:
    graph.execute(
        """
        CREATE TEMP TABLE other ON COMMIT DROP AS
        SELECT * FROM game_details WHERE player_id = 1628369 AND game_id = 22100020
        """
    )
    graph.execute("UPDATE other SET pts = 99")
    graph.execute("INSERT INTO game_details SELECT * FROM other")
    with pytest.raises(psycopg.errors.UniqueViolation):
        graph.execute("CALL load_graph()")


def test_an_empty_source_is_refused(graph: psycopg.Connection) -> None:
    graph.execute("TRUNCATE game_details")
    with pytest.raises(psycopg.errors.RaiseException, match="no players with minutes"):
        graph.execute("CALL load_graph()")


def test_a_game_without_a_result_has_no_winner(graph: psycopg.Connection) -> None:
    graph.execute("UPDATE games SET home_team_wins = NULL WHERE game_id = 22100020")
    graph.execute("CALL load_graph()")
    row = graph.execute(
        "SELECT properties ->> 'winning_team_id' FROM vertices WHERE identifier = '22100020'"
    ).fetchone()
    assert row == (None,)


def test_two_versions_of_a_team_are_refused(graph: psycopg.Connection) -> None:
    graph.execute("UPDATE teams SET city = 'Other' WHERE ctid = (SELECT min(ctid) FROM teams)")
    with pytest.raises(psycopg.errors.UniqueViolation):
        graph.execute("CALL load_graph()")


def test_nulls_are_refused(graph: psycopg.Connection) -> None:
    columns = {
        "vertices": "identifier vertex_type properties",
        "edges": "subject_identifier subject_type object_identifier object_type edge_type properties",
    }
    for table, names in columns.items():
        for column in names.split():
            with pytest.raises(psycopg.errors.NotNullViolation, match=f'column "{column}"'), graph.transaction():
                graph.execute(f"UPDATE {table} SET {column} = NULL")
