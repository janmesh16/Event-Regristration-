class EventModel:
    """Data-access operations for the `events` MySQL table."""

    @staticmethod
    def get_public_event(conn, event_id: int | None = None) -> dict | None:
        with conn.cursor() as cursor:
            if event_id is not None:
                cursor.execute(
                    """
                    SELECT id, event_code, title, description, start_time, end_time,
                           timezone, venue_name, status, max_capacity, confirmed_count
                    FROM events
                    WHERE id = %s
                    LIMIT 1
                    """,
                    (event_id,),
                )
            else:
                cursor.execute(
                    """
                    SELECT id, event_code, title, description, start_time, end_time,
                           timezone, venue_name, status, max_capacity, confirmed_count
                    FROM events
                    WHERE status IN ('OPEN', 'FULL')
                    ORDER BY start_time ASC, id ASC
                    LIMIT 1
                    """
                )
            return cursor.fetchone()

    @staticmethod
    def lock_event_for_registration(conn, event_id: int) -> dict | None:
        """
        Acquire an exclusive InnoDB row lock on the target event row (`FOR UPDATE`)
        to prevent concurrent capacity overbooking.
        """
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, event_code, title, status, max_capacity, confirmed_count,
                       registration_deadline, NOW() AS db_now
                FROM events
                WHERE id = %s
                FOR UPDATE
                """,
                (event_id,),
            )
            return cursor.fetchone()

    @staticmethod
    def increment_confirmed_count(conn, event_id: int) -> bool:
        """Atomically increment confirmed_count and mark FULL if capacity is reached."""
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE events
                SET confirmed_count = confirmed_count + 1,
                    status = CASE
                        WHEN confirmed_count + 1 >= max_capacity THEN 'FULL'
                        ELSE status
                    END
                WHERE id = %s AND confirmed_count < max_capacity
                """,
                (event_id,),
            )
            return cursor.rowcount == 1
