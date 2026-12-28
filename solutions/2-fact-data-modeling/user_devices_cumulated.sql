-- Homework 2. The days on which each user was active, by browser.

-- Grain: one row per user, browser and snapshot, from the first day that the user was seen with that browser.
-- A snapshot is the history as it was known at the end of a day, so a query must always filter by one.
CREATE TABLE user_devices_cumulated (
    -- Not BIGINT as in the course: the ids go up to 2^64, and half of the users do not fit.
    user_id numeric,
    browser_type text,
    -- In order, without repeated days. A missing day means nothing recorded, which is not always the same as no visit:
    -- the source has no events at all from 2023-01-19 20:55 to 2023-01-21 23:34.
    device_activity_datelist date[] NOT NULL,
    snapshot_date date,
    PRIMARY KEY (user_id, browser_type, snapshot_date)
);
