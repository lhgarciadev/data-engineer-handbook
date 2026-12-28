-- Homework 1. Grain: one row per actor and year, from the actor's first film on, with or without films that year.

CREATE TYPE film_stats AS (
    film text,
    votes integer,
    rating real,
    filmid text
);

CREATE TYPE quality_class AS ENUM ('bad', 'average', 'good', 'star');

CREATE TABLE actors (
    actorid text,
    actor text NOT NULL,
    films film_stats[] NOT NULL,
    quality_class quality_class NOT NULL,
    is_active boolean NOT NULL,
    current_year integer,
    PRIMARY KEY (actorid, current_year)
);
