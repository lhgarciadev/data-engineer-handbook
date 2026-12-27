-- Grain: one row per player and season, from the player's first season on, whether they played or not.
-- The source has no player id, and at least 10 names belong to two people, such as Patrick Ewing, father and son.
-- player_id joins name, draft year and college, which tells those apart. Known limits:
-- two people who share all three are merged, and no test can see it if their ages are close;
-- if the source corrects one of the three for some seasons only, that person splits in two;
-- if two people with one name play the same season, the source keeps only one of them.

CREATE TYPE season_stats AS (
    season integer,
    pts real,
    ast real,
    reb real,
    weight integer
);

CREATE TYPE scoring_class AS ENUM ('bad', 'average', 'good', 'star');

CREATE TABLE players (
    player_id text,
    player_name text NOT NULL,
    height text,
    college text,
    country text,
    draft_year text,
    draft_round text,
    draft_number text,
    seasons season_stats[] NOT NULL,
    scoring_class scoring_class NOT NULL,
    years_since_last_active integer NOT NULL,
    is_active boolean NOT NULL,
    current_season integer,
    PRIMARY KEY (player_id, current_season)
);
