-- The NBA as a graph: players, teams and games, and the relations between them.

CREATE TYPE vertex_type AS ENUM ('player', 'team', 'game');

CREATE TYPE edge_type AS ENUM ('plays_against', 'shares_team', 'plays_in', 'plays_on');

-- Grain: one row per player, team or game. The type is part of the key: an id could repeat between types.
-- properties is jsonb, not json as in the course: json values cannot be compared or grouped.
CREATE TABLE vertices (
    identifier text,
    vertex_type vertex_type,
    properties jsonb NOT NULL,
    PRIMARY KEY (identifier, vertex_type)
);

-- Grain: one row per pair of vertices and relation.
-- The foreign keys refuse an edge to a vertex that does not exist.
-- plays_against and shares_team have no direction and are stored once, with the higher player id as the subject:
-- to find the relations of a player, look at both sides.
CREATE TABLE edges (
    subject_identifier text,
    subject_type vertex_type,
    object_identifier text,
    object_type vertex_type,
    edge_type edge_type,
    properties jsonb NOT NULL,
    PRIMARY KEY (subject_identifier, subject_type, object_identifier, object_type, edge_type),
    FOREIGN KEY (subject_identifier, subject_type) REFERENCES vertices (identifier, vertex_type),
    FOREIGN KEY (object_identifier, object_type) REFERENCES vertices (identifier, vertex_type)
);

-- Grain: one row per player and game in which the player played. The whole graph starts from here, because
-- game_details repeats some rows, and also lists the players who did not play: those have no minutes.
-- DISTINCT and not DISTINCT ON: two different rows for a player and game must fail in the load, not lose one.
CREATE VIEW player_games AS
SELECT DISTINCT
    gd.player_id,
    gd.player_name,
    gd.game_id,
    g.game_date_est,
    gd.team_id,
    gd.team_abbreviation,
    gd.start_position,
    gd.pts
FROM game_details AS gd
INNER JOIN games AS g ON gd.game_id = g.game_id
WHERE gd.min IS NOT NULL;
