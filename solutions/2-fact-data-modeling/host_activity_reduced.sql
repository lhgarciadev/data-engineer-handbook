-- Homework 7. The hits and the unique visitors of each host by day, with a whole month in one row.

-- Grain: one row per month and host with any event in it. The position in the arrays is the day of the month.
-- A zero means that the day was loaded and the host had none. A null means that the day was not loaded, so the value is
-- not known: it is the case of 2023-01-20, when nothing was recorded from any host.
-- The zero of a day recorded in part is weaker: the source has no events from 2023-01-19 20:55 to 2023-01-21 23:34.
CREATE TABLE host_activity_reduced (
    month date, -- noqa: RF04, its first day; the name in the homework
    host text, -- noqa: RF04, the name in events
    -- Hits can be added, between days and between hosts.
    hit_array bigint[] NOT NULL,
    -- Unique visitors cannot: someone who came on three days would count three times. For a month, read the events.
    -- Events without a user are hits, but not visitors, so a day can have hits and zero visitors.
    unique_visitors bigint[] NOT NULL,
    PRIMARY KEY (month, host)
);
