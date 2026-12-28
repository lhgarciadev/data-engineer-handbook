-- Empties user_devices_cumulated and loads every day in order.

DO $$
DECLARE
    this_date date;
BEGIN
    -- Otherwise, on a loaded table, each call would also rebuild all the later days.
    TRUNCATE user_devices_cumulated;

    FOR this_date IN
        SELECT generate_series(min(event_time::date), max(event_time::date), interval '1 day')::date FROM events
    LOOP
        CALL load_user_devices_cumulated(this_date);
    END LOOP;
END;
$$;
