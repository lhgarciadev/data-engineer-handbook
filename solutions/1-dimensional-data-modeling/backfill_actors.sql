-- Empties actors and loads every year in order.

DO $$
BEGIN
    -- Otherwise, on a loaded table, each call would also rebuild all the later years.
    TRUNCATE actors;

    FOR this_year IN (SELECT min(year) FROM actor_films)..(SELECT max(year) FROM actor_films) LOOP
        CALL load_actors(this_year);
    END LOOP;
END;
$$;
