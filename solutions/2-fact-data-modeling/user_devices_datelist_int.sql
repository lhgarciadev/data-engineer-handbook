-- Homework 4. The active days of user_devices_cumulated as 32 bits, one per day.

-- Grain: the same, one row per user, browser and snapshot. Filter by one snapshot.
-- The first bit is the day of the snapshot, the second one is the day before, and so on. Older days are left out.
--
-- Active days in the last 7, the snapshot included: BIT_COUNT(datelist_int & B'1111111'::bit(32)).
-- To join the browsers of a user, use BIT_OR(datelist_int): adding their counts repeats the days with two browsers.
--
-- A view and not a table: it only depends on the list, so it is never out of date and there is nothing to load.
CREATE VIEW user_devices_datelist_int AS
SELECT
    udc.user_id,
    udc.browser_type,
    udc.snapshot_date,
    (
        -- B'1'::bit(32) is a one and 31 zeros: the day of the snapshot. Each day before it moves the one a place.
        -- BIT_OR and not SUM as in the course: with SUM, a repeated day would turn into the day after it.
        -- An empty list gives a null, and not zeros: every list has a day, so it would be an error of the load.
        SELECT BIT_OR(B'1'::bit(32) >> (udc.snapshot_date - active.day))
        FROM UNNEST(udc.device_activity_datelist) AS active (day)
    ) AS datelist_int
FROM user_devices_cumulated AS udc;
