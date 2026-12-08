class AttendeeModel:
    """Data-access operations for the `attendees` MySQL table."""

    @staticmethod
    def exists_by_event_and_email(conn, event_id: int, normalized_email: str) -> bool:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id
                FROM attendees
                WHERE event_id = %s AND normalized_email = %s
                LIMIT 1
                """,
                (event_id, normalized_email),
            )
            return cursor.fetchone() is not None

    @staticmethod
    def count_confirmed_by_event(conn, event_id: int) -> int:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT COUNT(*) AS confirmed_total
                FROM attendees
                WHERE event_id = %s AND registration_status = 'CONFIRMED'
                """,
                (event_id,),
            )
            row = cursor.fetchone()
            return int(row['confirmed_total']) if row else 0

    @staticmethod
    def get_id_by_registration_code(conn, registration_code: str) -> int | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id
                FROM attendees
                WHERE registration_code = %s
                LIMIT 1
                """,
                (registration_code,),
            )
            row = cursor.fetchone()
            return int(row['id']) if row else None

    @staticmethod
    def insert_attendee(
        conn,
        *,
        event_id: int,
        registration_code: str,
        full_name: str,
        email: str,
        normalized_email: str,
        phone: str | None,
        organization: str | None,
        ticket_type: str,
        notes_submitted: str | None,
    ) -> dict:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO attendees (
                    event_id,
                    registration_code,
                    full_name,
                    email,
                    normalized_email,
                    phone,
                    organization,
                    ticket_type,
                    registration_status,
                    notes_submitted
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'CONFIRMED', %s)
                """,
                (
                    event_id,
                    registration_code,
                    full_name,
                    email,
                    normalized_email,
                    phone,
                    organization,
                    ticket_type,
                    notes_submitted,
                ),
            )
            attendee_id = cursor.lastrowid
            cursor.execute(
                """
                SELECT id, registration_code, registration_status, registered_at
                FROM attendees
                WHERE id = %s
                LIMIT 1
                """,
                (attendee_id,),
            )
            return cursor.fetchone()
