-- Homework 1. Rebuilds game_details_deduped. Usage: CALL load_game_details_deduped();

CREATE OR REPLACE PROCEDURE load_game_details_deduped()
LANGUAGE plpgsql
AS $$
BEGIN
    -- Everything runs in the same transaction, so a rerun replaces the table.
    TRUNCATE game_details_deduped;

    -- DISTINCT and not ROW_NUMBER() or DISTINCT ON: those always leave one row per key, so they would choose between
    -- two different rows without saying it. Here the key refuses the second one, and the load fails.
    INSERT INTO game_details_deduped
    -- Seven players of one game, 22000070, have two different rows. In each one, this is the value of the rejected row.
    -- The source lists the 29 players of the game, and later 14 of them again: the rows of the second list are rejected.
    -- games confirms it only for Grant Williams: Boston has its 45 rebounds with the first list, and 44 with the second.
    WITH rejected (game_id, player_id, difference) AS (
        VALUES
        (22000070, 1626143, '{"comment": "DNP - Coach''s Decision"}'::jsonb), -- Jahlil Okafor
        (22000070, 1627759, '{"fga": 21}'), -- Jaylen Brown
        (22000070, 1629684, '{"fga": 6}'), -- Grant Williams
        (22000070, 1630165, '{"fga": 6}'), -- Killian Hayes
        (22000070, 1630191, '{"fga": 4}'), -- Isaiah Stewart
        (22000070, 1630202, '{"blk": 2}'), -- Payton Pritchard
        (22000070, 203924, '{"reb": 5}') -- Jerami Grant
    )

    SELECT DISTINCT
        gd.game_id,
        gd.team_id,
        gd.team_abbreviation,
        gd.team_city,
        gd.player_id,
        gd.player_name,
        gd.nickname,
        gd.start_position,
        -- Some copies only differ in the spaces at the end.
        RTRIM(gd.comment),
        gd.min,
        gd.fgm,
        gd.fga,
        gd.fg_pct,
        gd.fg3m,
        gd.fg3a,
        gd.fg3_pct,
        gd.ftm,
        gd.fta,
        gd.ft_pct,
        gd.oreb,
        gd.dreb,
        gd.reb,
        gd.ast,
        gd.stl,
        gd.blk,
        gd."TO",
        gd.pf,
        gd.pts,
        gd.plus_minus
    FROM game_details AS gd
    WHERE NOT EXISTS (
        SELECT 1
        FROM rejected AS r
        WHERE r.game_id = gd.game_id AND r.player_id = gd.player_id AND TO_JSONB(gd) @> r.difference
    );

    -- Without this, an empty source would leave an empty table.
    IF NOT FOUND THEN
        RAISE EXCEPTION 'game_details has no rows';
    END IF;

    -- Without this, a player whose only row is a rejected one would disappear.
    IF EXISTS (
        SELECT game_id, player_id FROM game_details
        EXCEPT
        SELECT game_id, player_id FROM game_details_deduped
    ) THEN
        RAISE EXCEPTION 'a player of game_details has no row left';
    END IF;
END;
$$;
