-- Rebuilds the whole graph from games, game_details and teams. Usage: CALL load_graph();

CREATE OR REPLACE PROCEDURE load_graph()
LANGUAGE plpgsql
AS $$
BEGIN
    -- Everything runs in the same transaction, so a rerun replaces the graph.
    TRUNCATE edges, vertices;

    -- One row per id: 8 players have two names, such as Enes Kanter and Enes Freedom. The latest one stays.
    INSERT INTO vertices (identifier, vertex_type, properties)
    SELECT
        player_id::text,
        'player',
        JSONB_BUILD_OBJECT(
            'player_name', (ARRAY_AGG(player_name ORDER BY game_date_est DESC, game_id DESC))[1],
            'games', COUNT(*),
            'points', SUM(pts)
        )
    FROM player_games
    GROUP BY player_id;

    -- DISTINCT and not DISTINCT ON: teams repeats every row, and two different rows for a team must fail.
    INSERT INTO vertices (identifier, vertex_type, properties)
    SELECT DISTINCT
        team_id::text,
        'team'::vertex_type,
        JSONB_BUILD_OBJECT(
            'abbreviation', abbreviation,
            'nickname', nickname,
            'city', city,
            'arena', arena,
            'year_founded', yearfounded
        )
    FROM teams;

    INSERT INTO vertices (identifier, vertex_type, properties)
    SELECT
        game_id::text,
        'game',
        JSONB_BUILD_OBJECT(
            'date', game_date_est,
            'season', season,
            'home_team_id', home_team_id,
            'visitor_team_id', visitor_team_id,
            'home_points', pts_home,
            'visitor_points', pts_away,
            'winning_team_id', CASE WHEN home_team_wins = 1 THEN home_team_id ELSE visitor_team_id END
        )
    FROM games;

    INSERT INTO edges (subject_identifier, subject_type, object_identifier, object_type, edge_type, properties)
    SELECT
        player_id::text,
        'player',
        game_id::text,
        'game',
        'plays_in',
        JSONB_BUILD_OBJECT(
            'start_position', start_position,
            'points', pts,
            'team_id', team_id,
            'team_abbreviation', team_abbreviation
        )
    FROM player_games;

    -- The course defines plays_on without a query. Without it, nothing would connect to the teams.
    INSERT INTO edges (subject_identifier, subject_type, object_identifier, object_type, edge_type, properties)
    SELECT
        player_id::text,
        'player',
        team_id::text,
        'team',
        'plays_on',
        JSONB_BUILD_OBJECT('games', COUNT(*), 'points', SUM(pts))
    FROM player_games
    GROUP BY player_id, team_id;

    -- A pair can have both relations: rivals in some games and teammates in others.
    -- Grouping by name too, as the course does, would split the players with two names.
    INSERT INTO edges (subject_identifier, subject_type, object_identifier, object_type, edge_type, properties)
    SELECT
        s.player_id::text,
        'player',
        o.player_id::text,
        'player',
        CASE WHEN s.team_id = o.team_id THEN 'shares_team' ELSE 'plays_against' END::edge_type AS relation,
        JSONB_BUILD_OBJECT('games', COUNT(*), 'subject_points', SUM(s.pts), 'object_points', SUM(o.pts))
    FROM player_games AS s
    INNER JOIN player_games AS o ON s.game_id = o.game_id AND s.player_id > o.player_id
    GROUP BY s.player_id, o.player_id, relation;
END;
$$;
