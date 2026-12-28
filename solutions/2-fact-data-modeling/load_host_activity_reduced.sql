-- Homework 8. Writes one day in the arrays of its month. Usage: CALL load_host_activity_reduced('2023-01-01');
-- Each day only writes its own position: the days can be loaded in any order, and a reload does not touch the others.

CREATE OR REPLACE PROCEDURE load_host_activity_reduced(p_date date)
LANGUAGE plpgsql
AS $$
DECLARE
    this_month date := DATE_TRUNC('month', p_date);
    this_day integer := EXTRACT(DAY FROM p_date);
    no_activity bigint[];
BEGIN
    -- Without this, a day that has not arrived, or whose events were lost, would have zeros and not nulls.
    IF NOT EXISTS (SELECT 1 FROM events WHERE event_time::date = p_date) THEN
        RAISE EXCEPTION 'events has no rows for %', p_date;
    END IF;

    -- The row of a host without events: a zero in each day loaded and a null in the others. All the hosts of a month
    -- have the same days loaded, so any of them serves.
    no_activity := (
        SELECT ARRAY_AGG(loaded.hits * 0 ORDER BY loaded.day)
        FROM UNNEST((SELECT hit_array FROM host_activity_reduced WHERE month = this_month LIMIT 1))
        WITH ORDINALITY AS loaded (hits, day)
    );

    -- A host seen for the first time in the month gets that row. The first load of a month has none to look at, and
    -- cannot start from an empty array: Postgres would give the first day written the first place.
    INSERT INTO host_activity_reduced (month, host, hit_array, unique_visitors)
    SELECT DISTINCT
        this_month,
        host,
        COALESCE(no_activity, ARRAY_FILL(NULL::bigint, ARRAY[this_day])),
        COALESCE(no_activity, ARRAY_FILL(NULL::bigint, ARRAY[this_day]))
    FROM events
    WHERE event_time::date = p_date
    ON CONFLICT (month, host) DO NOTHING;

    -- By position, and not at the end as in the course: a rerun replaces the day, and a skipped one leaves a null and
    -- does not move the later ones.
    WITH today AS (
        SELECT
            host,
            COUNT(*) AS hits,
            COUNT(DISTINCT user_id) AS visitors
        -- The source repeats every event, and here that would double the hits.
        FROM (SELECT DISTINCT * FROM events WHERE event_time::date = p_date) AS e
        GROUP BY host
    ),

    -- LEFT JOIN, because a host without events on this day has a zero, not a null.
    new_values AS (
        SELECT
            har.host,
            COALESCE(t.hits, 0) AS hits,
            COALESCE(t.visitors, 0) AS visitors
        FROM host_activity_reduced AS har
        LEFT JOIN today AS t ON har.host = t.host
        WHERE har.month = this_month
    )

    UPDATE host_activity_reduced AS har
    SET
        hit_array[this_day] = nv.hits,
        unique_visitors[this_day] = nv.visitors
    FROM new_values AS nv
    WHERE har.month = this_month AND har.host = nv.host;

    -- After a reload, a host whose only events were corrected has nothing left in the month.
    DELETE FROM host_activity_reduced
    WHERE month = this_month AND (SELECT SUM(hits) FROM UNNEST(hit_array) AS hits) = 0;
END;
$$;
