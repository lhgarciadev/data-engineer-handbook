-- Slowly changing dimension, type 2.
-- Grain: one row per player, period with the same scoring_class and is_active, and snapshot.
-- current_season is the snapshot: the history as it was known in that season. Always filter by one.
-- The period still open in a snapshot has end_season = current_season.

CREATE TABLE players_scd (
    player_id text,
    player_name text NOT NULL,
    scoring_class scoring_class NOT NULL,
    is_active boolean NOT NULL,
    start_season integer,
    end_season integer NOT NULL,
    current_season integer,
    PRIMARY KEY (player_id, start_season, current_season)
);
