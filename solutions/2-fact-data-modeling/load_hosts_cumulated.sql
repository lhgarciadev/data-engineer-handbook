-- Homework 6. Builds one snapshot from the one of the day before. Usage: CALL load_hosts_cumulated('2023-01-01');
-- Each day depends on the previous one, so reloading an old day also rebuilds the later ones already loaded.
-- An event that arrives late needs that reload: loading the next day does not look back.

CREATE OR REPLACE PROCEDURE load_hosts_cumulated(p_date date)
LANGUAGE plpgsql
AS $$
DECLARE
    last_loaded date := (SELECT max(snapshot_date) FROM hosts_cumulated);
    this_date date;
BEGIN
    -- Without this, a skipped day would restart every history and lose the past. Only the first day has nothing before
    -- it, neither in the table nor in the source.
    IF
        NOT EXISTS (SELECT 1 FROM hosts_cumulated WHERE snapshot_date = p_date - 1)
        AND (
            EXISTS (SELECT 1 FROM hosts_cumulated WHERE snapshot_date < p_date)
            OR EXISTS (SELECT 1 FROM events WHERE event_time::date < p_date)
        )
    THEN
        RAISE EXCEPTION 'load % before %', p_date - 1, p_date;
    END IF;

    -- Delete and insert run in the same transaction, so a rerun replaces the days.
    DELETE FROM hosts_cumulated WHERE snapshot_date >= p_date;

    FOR this_date IN SELECT generate_series(p_date, greatest(p_date, last_loaded), interval '1 day')::date LOOP
        -- Without this, a day that has not arrived, or whose events were lost, would leave every host without activity.
        -- The only day known to be empty is accepted by its name: nothing was recorded, and it will not arrive.
        IF this_date <> '2023-01-20' AND NOT EXISTS (SELECT 1 FROM events WHERE event_time::date = this_date) THEN
            RAISE EXCEPTION 'events has no rows for %', this_date;
        END IF;

        INSERT INTO hosts_cumulated (host, host_activity_datelist, snapshot_date)
        WITH yesterday AS (
            SELECT * FROM hosts_cumulated WHERE snapshot_date = this_date - 1
        ),

        -- DISTINCT, because a host has many events in a day.
        -- Events without a user count too, unlike in user_devices_cumulated: a visit is activity of the host.
        today AS (
            SELECT DISTINCT host FROM events WHERE event_time::date = this_date
        )

        SELECT
            COALESCE(y.host, t.host),
            COALESCE(y.host_activity_datelist, ARRAY[]::date[])
            || CASE WHEN t.host IS NULL THEN ARRAY[]::date[] ELSE ARRAY[this_date] END,
            this_date
        FROM yesterday AS y
        FULL OUTER JOIN today AS t ON y.host = t.host;
    END LOOP;
END;
$$;
