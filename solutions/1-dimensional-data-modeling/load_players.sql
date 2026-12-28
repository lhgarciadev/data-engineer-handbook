-- Builds one season of players from the season before it. Usage: CALL load_players(1998);
-- Each season depends on the previous one, so reloading an old season also rebuilds the later ones already loaded.

CREATE OR REPLACE PROCEDURE load_players(p_season integer)
LANGUAGE plpgsql
AS $$
DECLARE
    last_loaded integer := (SELECT max(current_season) FROM players);
    next_season integer := COALESCE(last_loaded + 1, (SELECT min(season) FROM player_seasons));
BEGIN
    -- Without this, a skipped season would restart every history and lose the past.
    IF p_season > next_season THEN
        RAISE EXCEPTION 'load season % before season %', next_season, p_season;
    END IF;

    -- Delete and insert run in the same transaction, so a rerun replaces the seasons.
    DELETE FROM players WHERE current_season >= p_season;

    FOR this_year IN p_season..greatest(p_season, last_loaded) LOOP
        -- Without this, a season that has not arrived would mark every player as inactive.
        IF NOT EXISTS (SELECT 1 FROM player_seasons WHERE season = this_year) THEN
            RAISE EXCEPTION 'player_seasons has no rows for season %', this_year;
        END IF;

        -- The column list ties each value to its column by name, not by the order of the table.
        INSERT INTO players (
            player_id, player_name, height, college, country, draft_year, draft_round, draft_number,
            seasons, scoring_class, years_since_last_active, is_active, current_season
        )
        WITH last_season AS (
            SELECT * FROM players WHERE current_season = this_year - 1
        ),

        this_season AS (
            -- With ||, a missing part makes the id null and the load fails, instead of mixing people.
            SELECT *, player_name || '|' || draft_year || '|' || college AS player_id
            FROM player_seasons
            WHERE season = this_year
        )

        SELECT
            COALESCE(ls.player_id, ts.player_id),
            COALESCE(ls.player_name, ts.player_name),
            COALESCE(ls.height, ts.height),
            COALESCE(ls.college, ts.college),
            COALESCE(ls.country, ts.country),
            COALESCE(ls.draft_year, ts.draft_year),
            COALESCE(ls.draft_round, ts.draft_round),
            COALESCE(ls.draft_number, ts.draft_number),
            COALESCE(ls.seasons, ARRAY[]::season_stats[])
            || CASE
                WHEN ts.season IS NULL THEN ARRAY[]::season_stats[]
                ELSE ARRAY[ROW(ts.season, ts.pts, ts.ast, ts.reb, ts.weight)::season_stats]
            END,
            CASE
                WHEN ts.season IS NULL THEN ls.scoring_class
                WHEN ts.pts > 20 THEN 'star'
                WHEN ts.pts > 15 THEN 'good'
                WHEN ts.pts > 10 THEN 'average'
                -- Not ELSE: without points the class is null and the load fails, instead of saying bad.
                WHEN ts.pts <= 10 THEN 'bad'
            END::scoring_class,
            CASE WHEN ts.season IS NULL THEN ls.years_since_last_active + 1 ELSE 0 END,
            ts.season IS NOT NULL,
            this_year
        FROM last_season AS ls
        FULL OUTER JOIN this_season AS ts ON ls.player_id = ts.player_id;
    END LOOP;
END;
$$;
