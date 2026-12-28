-- Homework 2. Builds one year of actors from the year before it. Usage: CALL load_actors(1971);
-- Each year depends on the previous one, so reloading an old year also rebuilds the later ones already loaded.

CREATE OR REPLACE PROCEDURE load_actors(p_year integer)
LANGUAGE plpgsql
AS $$
DECLARE
    last_loaded integer := (SELECT max(current_year) FROM actors);
    next_year integer := COALESCE(last_loaded + 1, (SELECT min(year) FROM actor_films));
BEGIN
    -- Without this, a skipped year would restart every history and lose the past.
    IF p_year > next_year THEN
        RAISE EXCEPTION 'load year % before year %', next_year, p_year;
    END IF;

    -- Delete and insert run in the same transaction, so a rerun replaces the years.
    DELETE FROM actors WHERE current_year >= p_year;

    FOR this_year IN p_year..greatest(p_year, last_loaded) LOOP
        -- Without this, a year that has not arrived would mark every actor as inactive.
        IF NOT EXISTS (SELECT 1 FROM actor_films WHERE year = this_year) THEN
            RAISE EXCEPTION 'actor_films has no rows for year %', this_year;
        END IF;

        INSERT INTO actors (actorid, actor, films, quality_class, is_active, current_year)
        WITH last_year AS (
            SELECT * FROM actors WHERE current_year = this_year - 1
        ),

        -- One row per actor before the join: an actor can have many films in a year.
        this_year_films AS (
            SELECT
                actorid,
                actor,
                ARRAY_AGG(ROW(film, votes, rating, filmid)::film_stats ORDER BY filmid) AS films,
                -- As REAL, the average of 5.9 and 8.1 is 7.0000002, and the actor would be good, not average.
                AVG(rating::numeric) AS avg_rating
            FROM actor_films
            WHERE year = this_year
            GROUP BY actorid, actor
        )

        SELECT
            COALESCE(ly.actorid, ty.actorid),
            COALESCE(ly.actor, ty.actor),
            COALESCE(ly.films, ARRAY[]::film_stats[]) || COALESCE(ty.films, ARRAY[]::film_stats[]),
            -- A year without films keeps the class of the most recent year with films.
            CASE
                WHEN ty.actorid IS NULL THEN ly.quality_class
                WHEN ty.avg_rating > 8 THEN 'star'
                WHEN ty.avg_rating > 7 THEN 'good'
                WHEN ty.avg_rating > 6 THEN 'average'
                -- Not ELSE: without ratings the class is null and the load fails, instead of saying bad.
                WHEN ty.avg_rating <= 6 THEN 'bad'
            END::quality_class,
            ty.actorid IS NOT NULL,
            this_year
        FROM last_year AS ly
        FULL OUTER JOIN this_year_films AS ty ON ly.actorid = ty.actorid;
    END LOOP;
END;
$$;
