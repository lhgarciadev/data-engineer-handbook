-- Empties players and loads every season in order.
-- Replaces the course's load_players_table_day2.sql, which stores games as points.

DO $$
BEGIN
    -- Otherwise, on a loaded table, each call would also rebuild all the later seasons.
    TRUNCATE players;

    FOR season IN 1996..2022 LOOP
        CALL load_players(season);
    END LOOP;
END;
$$;
