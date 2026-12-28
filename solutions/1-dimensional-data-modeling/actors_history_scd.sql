-- Homework 3. Slowly changing dimension, type 2.
-- Grain: one row per actor, period with the same quality_class and is_active, and snapshot.
-- current_year is the snapshot: the history as it was known in that year. Always filter by one.
-- start_date and end_date are the names the homework asks for, and hold years, the only date of the source.
-- The period still open in a snapshot has end_date = current_year.

CREATE TABLE actors_history_scd (
    actorid text,
    actor text NOT NULL,
    quality_class quality_class NOT NULL,
    is_active boolean NOT NULL,
    start_date integer,
    end_date integer NOT NULL,
    current_year integer,
    PRIMARY KEY (actorid, start_date, current_year)
);
