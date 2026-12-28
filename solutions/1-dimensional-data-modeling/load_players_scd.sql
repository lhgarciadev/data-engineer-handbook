-- Builds one snapshot of players_scd from the whole history in players. Usage: CALL load_players_scd(2021);
-- After reloading players, run it again: the snapshot does not see the change by itself.

CREATE OR REPLACE PROCEDURE load_players_scd(p_season integer)
LANGUAGE plpgsql
AS $$
BEGIN
    -- Without this, the snapshot would say it reaches a season that players does not have.
    IF NOT EXISTS (SELECT 1 FROM players WHERE current_season = p_season) THEN
        RAISE EXCEPTION 'players has no rows for season %', p_season;
    END IF;

    -- Delete and insert run in the same transaction, so a rerun replaces the snapshot.
    DELETE FROM players_scd WHERE current_season = p_season;

    INSERT INTO players_scd (
        player_id, player_name, scoring_class, is_active, start_season, end_season, current_season
    )
    -- 1. Mark the seasons that differ from the one before. In a player's first season LAG gives null, and
    -- IS DISTINCT FROM marks it as a change, so periods count from 1. With <> they would count from 0.
    WITH changes AS (
        SELECT
            player_id,
            player_name,
            scoring_class,
            is_active,
            current_season,
            scoring_class IS DISTINCT FROM LAG(scoring_class) OVER by_season
            OR is_active IS DISTINCT FROM LAG(is_active) OVER by_season AS did_change
        FROM players
        WHERE current_season <= p_season
        WINDOW by_season AS (PARTITION BY player_id ORDER BY current_season)
    ),

    -- 2. Count the changes so far: every season of a period gets the same number.
    periods AS (
        SELECT
            *,
            COUNT(*) FILTER (WHERE did_change) OVER (PARTITION BY player_id ORDER BY current_season) AS period
        FROM changes
    )

    -- 3. Each period becomes one row. Grouping by period keeps apart two periods with the same values.
    SELECT
        player_id,
        player_name,
        scoring_class,
        is_active,
        MIN(current_season),
        MAX(current_season),
        p_season
    FROM periods
    GROUP BY player_id, player_name, scoring_class, is_active, period;
END;
$$;
