-- Homework 1. game_details without its repeated rows.

-- Grain: one row per player and game, whether they played or not: those who did not play have no minutes.
-- The team is not part of the key: a player with two teams in a game is an error, and the key must refuse it.
CREATE TABLE game_details_deduped (
    LIKE game_details,
    PRIMARY KEY (game_id, player_id)
);
