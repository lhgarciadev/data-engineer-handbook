-- Homework 3. Builds one snapshot from the one of the day before.
-- Usage: CALL load_user_devices_cumulated('2023-01-01');
-- Each day depends on the previous one, so reloading an old day also rebuilds the later ones already loaded.

CREATE OR REPLACE PROCEDURE load_user_devices_cumulated(p_date date)
LANGUAGE plpgsql
AS $$
DECLARE
    last_loaded date := (SELECT max(snapshot_date) FROM user_devices_cumulated);
    next_date date := COALESCE(last_loaded + 1, (SELECT min(event_time::date) FROM events));
    this_date date;
BEGIN
    -- Without this, a skipped day would restart every history and lose the past.
    IF p_date > next_date THEN
        RAISE EXCEPTION 'load % before %', next_date, p_date;
    END IF;

    -- Delete and insert run in the same transaction, so a rerun replaces the days.
    DELETE FROM user_devices_cumulated WHERE snapshot_date >= p_date;

    FOR this_date IN SELECT generate_series(p_date, greatest(p_date, last_loaded), interval '1 day')::date LOOP
        -- Without this, a day that has not arrived would leave everyone without activity. A day without events is
        -- accepted when there are later ones: nothing was recorded on 2023-01-20, and it will not arrive.
        IF NOT EXISTS (SELECT 1 FROM events WHERE event_time::date >= this_date) THEN
            RAISE EXCEPTION 'events has no rows from % on', this_date;
        END IF;

        INSERT INTO user_devices_cumulated (user_id, browser_type, device_activity_datelist, snapshot_date)
        WITH yesterday AS (
            SELECT * FROM user_devices_cumulated WHERE snapshot_date = this_date - 1
        ),

        -- DISTINCT, because a user has many events in a day, and both sources repeat every row.
        -- LEFT JOIN, because some events have no device: without them, 4 users would disappear.
        today AS (
            SELECT DISTINCT
                e.user_id,
                COALESCE(d.browser_type, 'unknown') AS browser_type
            FROM events AS e
            LEFT JOIN devices AS d ON e.device_id = d.device_id
            -- An event without user cannot be given to anyone.
            WHERE e.event_time::date = this_date AND e.user_id IS NOT NULL
        )

        SELECT
            COALESCE(y.user_id, t.user_id),
            COALESCE(y.browser_type, t.browser_type),
            COALESCE(y.device_activity_datelist, ARRAY[]::date[])
            || CASE WHEN t.user_id IS NULL THEN ARRAY[]::date[] ELSE ARRAY[this_date] END,
            this_date
        FROM yesterday AS y
        FULL OUTER JOIN today AS t ON y.user_id = t.user_id AND y.browser_type = t.browser_type;
    END LOOP;
END;
$$;
