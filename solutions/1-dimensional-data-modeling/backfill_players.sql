-- Empties players and loads every season in order.
-- Replaces the course's load_players_table_day2.sql, which stores games as points.

DO $$
BEGIN
    -- Otherwise, on a loaded table, each call would also rebuild all the later seasons.
    TRUNCATE players;

    FOR this_year IN (SELECT min(season) FROM player_seasons)..(SELECT max(season) FROM player_seasons) LOOP
        CALL load_players(this_year);
    END LOOP;
END;
$$;
