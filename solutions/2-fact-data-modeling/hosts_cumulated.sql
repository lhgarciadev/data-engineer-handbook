-- Homework 5. The days on which each host had any activity.

-- Grain: one row per host and snapshot, from the first day that the host was seen.
-- A snapshot is the history until that day, so a query must always filter by one.
CREATE TABLE hosts_cumulated (
    host text, -- noqa: RF04, the name in events
    -- In order, without repeated days. A missing day means nothing recorded, which is not always the same as no visit:
    -- the source has no events at all from 2023-01-19 20:55 to 2023-01-21 23:34.
    host_activity_datelist date[] NOT NULL,
    snapshot_date date,
    PRIMARY KEY (host, snapshot_date)
);
