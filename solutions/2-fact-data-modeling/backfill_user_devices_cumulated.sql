-- Empties user_devices_cumulated and loads every day in order.

DO $$
DECLARE
    this_date date;
BEGIN
    -- Without this, the loop would have no days, and the table would stay empty.
    IF NOT EXISTS (SELECT 1 FROM events) THEN
        RAISE EXCEPTION 'events has no rows';
    END IF;

    -- Otherwise, on a loaded table, each call would also rebuild all the later days.
    TRUNCATE user_devices_cumulated;

    FOR this_date IN
        SELECT generate_series(min(event_time::date), max(event_time::date), interval '1 day')::date FROM events
    LOOP
        CALL load_user_devices_cumulated(this_date);
    END LOOP;
END;
$$;
