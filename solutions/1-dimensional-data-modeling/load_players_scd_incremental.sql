-- Builds one snapshot of players_scd from the snapshot before it and a single season of players.
-- Usage: CALL load_players_scd_incremental(2022);
-- It gives the same rows as load_players_scd, which reads the whole history, only while that history does not
-- change. After reloading an old season of players, use load_players_scd: this one would keep the old values, and
-- could show the correction as a change of this season.
-- Later snapshots do not see a rerun of this one: load them again, in order.

CREATE OR REPLACE PROCEDURE load_players_scd_incremental(p_season integer)
LANGUAGE plpgsql
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM players WHERE current_season = p_season) THEN
        RAISE EXCEPTION 'players has no rows for season %', p_season;
    END IF;

    -- Without this, every player would look new and lose the past.
    IF NOT EXISTS (SELECT 1 FROM players_scd WHERE current_season = p_season - 1) THEN
        RAISE EXCEPTION 'load snapshot % before snapshot %', p_season - 1, p_season;
    END IF;

    -- Delete and insert run in the same transaction, so a rerun replaces the snapshot.
    DELETE FROM players_scd WHERE current_season = p_season;

    INSERT INTO players_scd (
        player_id, player_name, scoring_class, is_active, start_season, end_season, current_season
    )
    WITH previous AS (
        SELECT * FROM players_scd WHERE current_season = p_season - 1
    ),

    this_season AS (
        SELECT * FROM players WHERE current_season = p_season
    ),

    -- The players whose open period goes on. Every other period stays as it was.
    unchanged AS (
        SELECT p.player_id, p.start_season
        FROM previous AS p
        INNER JOIN this_season AS ts ON p.player_id = ts.player_id
        WHERE p.end_season = p_season - 1
            AND p.scoring_class = ts.scoring_class
            AND p.is_active = ts.is_active
    )

    -- 1. All the previous periods. The ones that go on reach this season.
    SELECT
        p.player_id,
        p.player_name,
        p.scoring_class,
        p.is_active,
        p.start_season,
        CASE WHEN u.player_id IS NULL THEN p.end_season ELSE p_season END,
        p_season
    FROM previous AS p
    LEFT JOIN unchanged AS u ON p.player_id = u.player_id AND p.start_season = u.start_season

    UNION ALL

    -- 2. A new period for everyone else: players who changed and players seen for the first time.
    SELECT
        ts.player_id,
        ts.player_name,
        ts.scoring_class,
        ts.is_active,
        p_season,
        p_season,
        p_season
    FROM this_season AS ts
    WHERE NOT EXISTS (SELECT 1 FROM unchanged AS u WHERE u.player_id = ts.player_id);
END;
$$;
