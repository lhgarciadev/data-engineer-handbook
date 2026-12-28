-- Homework 3. Builds one snapshot from the one of the day before.
-- Usage: CALL load_user_devices_cumulated('2023-01-01');
-- Each day depends on the previous one, so reloading an old day also rebuilds the later ones already loaded.
-- An event that arrives late needs that reload: loading the next day does not look back.

CREATE OR REPLACE PROCEDURE load_user_devices_cumulated(p_date date)
LANGUAGE plpgsql
AS $$
DECLARE
    last_loaded date := (SELECT max(snapshot_date) FROM user_devices_cumulated);
    this_date date;
BEGIN
    -- Without this, a skipped day would restart every history and lose the past. Only the first day has nothing before
    -- it, neither in the table nor in the source.
    IF
        NOT EXISTS (SELECT 1 FROM user_devices_cumulated WHERE snapshot_date = p_date - 1)
        AND (
            EXISTS (SELECT 1 FROM user_devices_cumulated WHERE snapshot_date < p_date)
            OR EXISTS (SELECT 1 FROM events WHERE event_time::date < p_date)
        )
    THEN
        RAISE EXCEPTION 'load % before %', p_date - 1, p_date;
    END IF;

    -- Delete and insert run in the same transaction, so a rerun replaces the days.
    DELETE FROM user_devices_cumulated WHERE snapshot_date >= p_date;

    FOR this_date IN SELECT generate_series(p_date, greatest(p_date, last_loaded), interval '1 day')::date LOOP
        -- Without this, a day that has not arrived, or whose events were lost, would leave everyone without activity.
        -- The only day known to be empty is accepted by its name: nothing was recorded, and it will not arrive.
        IF this_date <> '2023-01-20' AND NOT EXISTS (SELECT 1 FROM events WHERE event_time::date = this_date) THEN
            RAISE EXCEPTION 'events has no rows for %', this_date;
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
                -- Not COALESCE: a device that is not in devices gives a null, and the key refuses it.
                CASE WHEN e.device_id IS NULL THEN 'unknown' ELSE d.browser_type END AS browser_type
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
