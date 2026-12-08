def _escape_like(term: str) -> str:
    return term.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


class AdminQueryModel:
    """Indexed, parameterized SQL queries for the administrative dashboard and attendee management."""

    @staticmethod
    def get_dashboard_aggregates(conn, *, scoped_event_id: int | None = None) -> dict:
        from app.models.request_routing import RequestRoutingModel

        event_clause_att = 'AND event_id = %s' if scoped_event_id is not None else ''
        event_clause_ev = 'WHERE id = %s' if scoped_event_id is not None else ''
        params = (scoped_event_id,) if scoped_event_id is not None else ()

        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT COUNT(*) AS total_registrations
                FROM attendees
                WHERE registration_status = 'CONFIRMED' {event_clause_att}
                """,
                params,
            )
            reg_row = cursor.fetchone() or {}

            cursor.execute(
                f"""
                SELECT
                    COUNT(*) AS total_events,
                    COALESCE(SUM(CASE WHEN status != 'CANCELLED' THEN max_capacity ELSE 0 END), 0) AS total_capacity,
                    COALESCE(SUM(CASE WHEN status != 'CANCELLED' THEN GREATEST(0, CAST(max_capacity AS SIGNED) - CAST(confirmed_count AS SIGNED)) ELSE 0 END), 0) AS available_seats
                FROM events
                {event_clause_ev}
                """,
                params,
            )
            ev_row = cursor.fetchone() or {}

            cursor.execute(
                f"""
                SELECT COUNT(*) AS pending_special_requests
                FROM special_requests
                WHERE status IN ('PENDING', 'PENDING_REVIEW', 'UNASSIGNED', 'IN_REVIEW') {event_clause_att}
                """,
                params,
            )
            sr_row = cursor.fetchone() or {}

            routing_agg = RequestRoutingModel.get_routing_aggregates(conn, scoped_event_id=scoped_event_id)

            return {
                'total_registrations': int(reg_row.get('total_registrations') or 0),
                'total_events': int(ev_row.get('total_events') or 0),
                'total_capacity': int(ev_row.get('total_capacity') or 0),
                'available_seats': int(ev_row.get('available_seats') or 0),
                'pending_special_requests': int(sr_row.get('pending_special_requests') or 0),
                **routing_agg,
            }

    @staticmethod
    def get_events_overview(conn) -> list[dict]:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, event_code, title, start_time, end_time, timezone,
                       venue_name, max_capacity, confirmed_count, status
                FROM events
                ORDER BY start_time ASC, id ASC
                """
            )
            return list(cursor.fetchall())

    @staticmethod
    def get_recent_registrations(conn, limit: int = 8) -> list[dict]:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT a.id,
                       a.registration_code,
                       a.full_name,
                       a.email,
                       a.ticket_type,
                       a.registration_status,
                       a.registered_at,
                       e.id AS event_id,
                       e.title AS event_title
                FROM attendees a
                INNER JOIN events e ON e.id = a.event_id
                ORDER BY a.registered_at DESC, a.id DESC
                LIMIT %s
                """,
                (int(limit),),
            )
            return list(cursor.fetchall())

    @staticmethod
    def get_registration_trends(conn, days: int = 14) -> list[dict]:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT DATE(registered_at) AS reg_date,
                       COUNT(*) AS confirmed_count
                FROM attendees
                WHERE registration_status = 'CONFIRMED'
                  AND registered_at >= DATE_SUB(UTC_TIMESTAMP(), INTERVAL %s DAY)
                GROUP BY DATE(registered_at)
                ORDER BY reg_date ASC
                """,
                (int(days),),
            )
            return list(cursor.fetchall())

    @staticmethod
    def list_attendees_paginated(
        conn,
        *,
        page: int,
        limit: int,
        search: str | None = None,
        event_id: int | None = None,
        status: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> tuple[list[dict], int]:
        where_clauses: list[str] = []
        params: list = []

        if event_id is not None:
            where_clauses.append('a.event_id = %s')
            params.append(event_id)

        if status is not None:
            where_clauses.append('a.registration_status = %s')
            params.append(status)

        if date_from is not None:
            where_clauses.append('a.registered_at >= %s')
            params.append(f'{date_from} 00:00:00')

        if date_to is not None:
            where_clauses.append('a.registered_at <= %s')
            params.append(f'{date_to} 23:59:59')

        if search is not None:
            like_pattern = f'%{_escape_like(search.lower())}%'
            where_clauses.append(
                "(LOWER(a.full_name) LIKE %s ESCAPE '\\\\' "
                "OR a.normalized_email LIKE %s ESCAPE '\\\\' "
                "OR LOWER(a.registration_code) LIKE %s ESCAPE '\\\\')"
            )
            params.extend([like_pattern, like_pattern, like_pattern])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ''

        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT COUNT(*) AS total_items
                FROM attendees a
                {where_sql}
                """,
                tuple(params),
            )
            count_row = cursor.fetchone()
            total_items = int(count_row['total_items']) if count_row else 0

            offset = (page - 1) * limit
            # Special accommodation notes (`notes_submitted`) are intentionally excluded
            # from the paginated list view and restricted to the authorized detail view.
            cursor.execute(
                f"""
                SELECT a.id,
                       a.registration_code,
                       a.event_id,
                       e.title AS event_title,
                       a.full_name,
                       a.email,
                       a.organization,
                       a.phone,
                       a.ticket_type,
                       a.registration_status,
                       (a.notes_submitted IS NOT NULL AND CHAR_LENGTH(TRIM(a.notes_submitted)) > 0) AS has_special_requirements,
                       a.registered_at
                FROM attendees a
                INNER JOIN events e ON e.id = a.event_id
                {where_sql}
                ORDER BY a.registered_at DESC, a.id DESC
                LIMIT %s OFFSET %s
                """,
                tuple(params + [limit, offset]),
            )
            items = list(cursor.fetchall())
            return items, total_items

    @staticmethod
    def get_attendee_detail(conn, attendee_id: int) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT a.id,
                       a.registration_code,
                       a.event_id,
                       e.event_code,
                       e.title AS event_title,
                       e.start_time AS event_start_time,
                       e.venue_name AS event_venue_name,
                       a.full_name,
                       a.email,
                       a.organization,
                       a.phone,
                       a.ticket_type,
                       a.registration_status,
                       a.notes_submitted,
                       a.registered_at,
                       a.updated_at
                FROM attendees a
                INNER JOIN events e ON e.id = a.event_id
                WHERE a.id = %s
                LIMIT 1
                """,
                (attendee_id,),
            )
            attendee = cursor.fetchone()
            if not attendee:
                return None

            cursor.execute(
                """
                SELECT id, request_type, description, source_channel, priority, status, created_at
                FROM special_requests
                WHERE attendee_id = %s
                ORDER BY created_at DESC, id DESC
                """,
                (attendee_id,),
            )
            attendee['linked_special_requests'] = list(cursor.fetchall())
            return attendee

    @staticmethod
    def list_special_requests_paginated(
        conn,
        *,
        page: int,
        limit: int,
        event_id: int | None = None,
        status: str | None = None,
        request_type: str | None = None,
    ) -> tuple[list[dict], int]:
        where_clauses: list[str] = []
        params: list = []

        if event_id is not None:
            where_clauses.append('sr.event_id = %s')
            params.append(event_id)
        if status is not None:
            where_clauses.append('sr.status = %s')
            params.append(status)
        if request_type is not None:
            where_clauses.append('sr.request_type = %s')
            params.append(request_type)

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ''

        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT COUNT(*) AS total_items
                FROM special_requests sr
                {where_sql}
                """,
                tuple(params),
            )
            count_row = cursor.fetchone()
            total_items = int(count_row['total_items']) if count_row else 0

            offset = (page - 1) * limit
            cursor.execute(
                f"""
                SELECT sr.id,
                       sr.event_id,
                       e.title AS event_title,
                       sr.attendee_id,
                       a.full_name AS attendee_name,
                       sr.requester_email,
                       sr.request_type,
                       sr.description,
                       sr.source_channel,
                       sr.priority,
                       sr.status,
                       sr.created_at
                FROM special_requests sr
                INNER JOIN events e ON e.id = sr.event_id
                LEFT JOIN attendees a ON a.id = sr.attendee_id
                {where_sql}
                ORDER BY sr.created_at DESC, sr.id DESC
                LIMIT %s OFFSET %s
                """,
                tuple(params + [limit, offset]),
            )
            return list(cursor.fetchall()), total_items
