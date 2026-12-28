-- Homework 4. Builds one snapshot of actors_history_scd from the whole history in actors.
-- Usage: CALL load_actors_history_scd(2020);
-- After reloading actors, run it again: the snapshot does not see the change by itself.

CREATE OR REPLACE PROCEDURE load_actors_history_scd(p_year integer)
LANGUAGE plpgsql
AS $$
BEGIN
    -- Without this, the snapshot would say it reaches a year that actors does not have.
    IF NOT EXISTS (SELECT 1 FROM actors WHERE current_year = p_year) THEN
        RAISE EXCEPTION 'actors has no rows for year %', p_year;
    END IF;

    -- Delete and insert run in the same transaction, so a rerun replaces the snapshot.
    DELETE FROM actors_history_scd WHERE current_year = p_year;

    INSERT INTO actors_history_scd (
        actorid, actor, quality_class, is_active, start_date, end_date, current_year
    )
    -- 1. Mark the years that differ from the one before. In an actor's first year LAG gives null, and
    -- IS DISTINCT FROM marks it as a change.
    WITH changes AS (
        SELECT
            actorid,
            actor,
            quality_class,
            is_active,
            current_year,
            quality_class IS DISTINCT FROM LAG(quality_class) OVER by_year
            OR is_active IS DISTINCT FROM LAG(is_active) OVER by_year AS did_change
        FROM actors
        WHERE current_year <= p_year
        WINDOW by_year AS (PARTITION BY actorid ORDER BY current_year)
    ),

    -- 2. Count the changes so far: every year of a period gets the same number.
    periods AS (
        SELECT
            *,
            COUNT(*) FILTER (WHERE did_change) OVER (PARTITION BY actorid ORDER BY current_year) AS period
        FROM changes
    )

    -- 3. Each period becomes one row. Grouping by period keeps apart two periods with the same values.
    SELECT
        actorid,
        actor,
        quality_class,
        is_active,
        MIN(current_year),
        MAX(current_year),
        p_year
    FROM periods
    GROUP BY actorid, actor, quality_class, is_active, period;
END;
$$;
