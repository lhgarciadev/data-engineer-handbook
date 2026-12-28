-- Empties host_activity_reduced and loads every day.

DO $$
DECLARE
    this_date date;
BEGIN
    -- Without this, the loop would have no days, and the table would stay empty.
    IF NOT EXISTS (SELECT 1 FROM events) THEN
        RAISE EXCEPTION 'events has no rows';
    END IF;

    TRUNCATE host_activity_reduced;

    FOR this_date IN
        SELECT generate_series(min(event_time::date), max(event_time::date), interval '1 day')::date FROM events
    LOOP
        -- The only day known to be empty stays as a null, unless its events arrive. Any other empty day between the first
        -- and the last of the source makes the load fail.
        CONTINUE WHEN
            this_date = '2023-01-20'
            AND NOT EXISTS (SELECT 1 FROM events WHERE event_time::date = this_date);
        CALL load_host_activity_reduced(this_date);
    END LOOP;
END;
$$;
