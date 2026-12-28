-- Homework 5. Builds one snapshot of actors_history_scd from the snapshot before it and a single year of actors.
-- Usage: CALL load_actors_history_scd_incremental(2021);
-- It gives the same rows as load_actors_history_scd, which reads the whole history, only while that history does
-- not change. After reloading an old year of actors, use load_actors_history_scd: this one would keep the old
-- values, and could show the correction as a change of this year.
-- Later snapshots do not see a rerun of this one: load them again, in order.

CREATE OR REPLACE PROCEDURE load_actors_history_scd_incremental(p_year integer)
LANGUAGE plpgsql
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM actors WHERE current_year = p_year) THEN
        RAISE EXCEPTION 'actors has no rows for year %', p_year;
    END IF;

    -- Without this, every actor would look new and lose the past.
    IF NOT EXISTS (SELECT 1 FROM actors_history_scd WHERE current_year = p_year - 1) THEN
        RAISE EXCEPTION 'load snapshot % before snapshot %', p_year - 1, p_year;
    END IF;

    -- Delete and insert run in the same transaction, so a rerun replaces the snapshot.
    DELETE FROM actors_history_scd WHERE current_year = p_year;

    INSERT INTO actors_history_scd (
        actorid, actor, quality_class, is_active, start_date, end_date, current_year
    )
    WITH previous AS (
        SELECT * FROM actors_history_scd WHERE current_year = p_year - 1
    ),

    this_year AS (
        SELECT * FROM actors WHERE current_year = p_year
    ),

    -- The actors whose open period goes on. Every other period stays as it was.
    unchanged AS (
        SELECT p.actorid, p.start_date
        FROM previous AS p
        INNER JOIN this_year AS ty ON p.actorid = ty.actorid
        WHERE p.end_date = p_year - 1
            AND p.quality_class = ty.quality_class
            AND p.is_active = ty.is_active
    )

    -- 1. All the previous periods. The ones that go on reach this year.
    SELECT
        p.actorid,
        p.actor,
        p.quality_class,
        p.is_active,
        p.start_date,
        CASE WHEN u.actorid IS NULL THEN p.end_date ELSE p_year END,
        p_year
    FROM previous AS p
    LEFT JOIN unchanged AS u ON p.actorid = u.actorid AND p.start_date = u.start_date

    UNION ALL

    -- 2. A new period for everyone else: actors who changed and actors seen for the first time.
    SELECT
        ty.actorid,
        ty.actor,
        ty.quality_class,
        ty.is_active,
        p_year,
        p_year,
        p_year
    FROM this_year AS ty
    WHERE NOT EXISTS (SELECT 1 FROM unchanged AS u WHERE u.actorid = ty.actorid);
END;
$$;
