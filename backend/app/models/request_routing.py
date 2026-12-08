import uuid
import pymysql


class RequestRoutingModel:
    """Data-access layer for special requests, escalations, internal notes, audit history, and alerts."""

    @staticmethod
    def create_special_request_idempotent(
        conn,
        *,
        event_id: int,
        attendee_id: int | None,
        requester_email: str | None,
        request_type: str,
        requirement_category: str | None,
        description: str,
        original_request_text: str | None,
        source_channel: str,
        source_reference: str | None,
        ai_confidence: float | None,
        priority: str,
        status: str,
        analysis_id: int | None,
        idempotency_key: str,
    ) -> tuple[dict, bool]:
        """Insert a special request idempotently using idempotency_key. Returns (row, created)."""
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT * FROM special_requests
                WHERE idempotency_key = %s
                LIMIT 1
                FOR UPDATE
                """,
                (idempotency_key,),
            )
            existing = cursor.fetchone()
            if existing:
                return existing, False

            temp_ref = f'TMP-{uuid.uuid4().hex[:12].upper()}'
            try:
                cursor.execute(
                    """
                    INSERT INTO special_requests (
                        request_reference, event_id, attendee_id, requester_email,
                        request_type, requirement_category, description, original_request_text,
                        source_channel, source_reference, ai_confidence, priority, status,
                        analysis_id, idempotency_key
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        temp_ref,
                        event_id,
                        attendee_id,
                        requester_email,
                        request_type,
                        requirement_category,
                        description,
                        original_request_text,
                        source_channel,
                        source_reference,
                        ai_confidence,
                        priority,
                        status,
                        analysis_id,
                        idempotency_key,
                    ),
                )
            except pymysql.err.IntegrityError as exc:
                if exc.args and exc.args[0] == 1062:
                    cursor.execute(
                        "SELECT * FROM special_requests WHERE idempotency_key = %s LIMIT 1",
                        (idempotency_key,),
                    )
                    dup = cursor.fetchone()
                    if dup:
                        return dup, False
                raise

            row_id = int(cursor.lastrowid)
            formatted_ref = f'REQ-{row_id:05d}'
            cursor.execute(
                "UPDATE special_requests SET request_reference = %s WHERE id = %s",
                (formatted_ref, row_id),
            )
            cursor.execute("SELECT * FROM special_requests WHERE id = %s LIMIT 1", (row_id,))
            return cursor.fetchone(), True

    @staticmethod
    def create_escalation_idempotent(
        conn,
        *,
        event_id: int,
        attendee_id: int | None,
        session_id: str,
        requester_email: str | None,
        user_question: str,
        question_category: str,
        escalation_reason: str,
        ai_confidence: float | None,
        status: str,
        idempotency_key: str,
    ) -> tuple[dict, bool]:
        """Insert an escalation idempotently using idempotency_key. Returns (row, created)."""
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT * FROM escalations
                WHERE idempotency_key = %s
                LIMIT 1
                FOR UPDATE
                """,
                (idempotency_key,),
            )
            existing = cursor.fetchone()
            if existing:
                return existing, False

            temp_ref = f'TMP-{uuid.uuid4().hex[:12].upper()}'
            try:
                cursor.execute(
                    """
                    INSERT INTO escalations (
                        escalation_reference, event_id, attendee_id, session_id,
                        requester_email, user_question, question_category,
                        escalation_reason, ai_confidence, status, idempotency_key
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        temp_ref,
                        event_id,
                        attendee_id,
                        session_id,
                        requester_email,
                        user_question,
                        question_category,
                        escalation_reason,
                        ai_confidence,
                        status,
                        idempotency_key,
                    ),
                )
            except pymysql.err.IntegrityError as exc:
                if exc.args and exc.args[0] == 1062:
                    cursor.execute(
                        "SELECT * FROM escalations WHERE idempotency_key = %s LIMIT 1",
                        (idempotency_key,),
                    )
                    dup = cursor.fetchone()
                    if dup:
                        return dup, False
                raise

            row_id = int(cursor.lastrowid)
            formatted_ref = f'ESC-{row_id:05d}'
            cursor.execute(
                "UPDATE escalations SET escalation_reference = %s WHERE id = %s",
                (formatted_ref, row_id),
            )
            cursor.execute("SELECT * FROM escalations WHERE id = %s LIMIT 1", (row_id,))
            return cursor.fetchone(), True

    @staticmethod
    def create_internal_alert_idempotent(
        conn,
        *,
        event_id: int,
        entity_type: str,
        entity_id: int,
        target_role: str,
        target_admin_id: int | None,
        title: str,
        idempotency_key: str,
    ) -> tuple[dict, bool]:
        """Insert a database-backed internal staff alert idempotently."""
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM staff_internal_alerts WHERE idempotency_key = %s LIMIT 1 FOR UPDATE",
                (idempotency_key,),
            )
            existing = cursor.fetchone()
            if existing:
                return existing, False

            try:
                cursor.execute(
                    """
                    INSERT INTO staff_internal_alerts (
                        event_id, entity_type, entity_id, target_role,
                        target_admin_id, title, is_read, idempotency_key
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, FALSE, %s)
                    """,
                    (
                        event_id,
                        entity_type,
                        entity_id,
                        target_role,
                        target_admin_id,
                        title[:255],
                        idempotency_key,
                    ),
                )
            except pymysql.err.IntegrityError as exc:
                if exc.args and exc.args[0] == 1062:
                    cursor.execute(
                        "SELECT * FROM staff_internal_alerts WHERE idempotency_key = %s LIMIT 1",
                        (idempotency_key,),
                    )
                    dup = cursor.fetchone()
                    if dup:
                        return dup, False
                raise

            row_id = int(cursor.lastrowid)
            cursor.execute("SELECT * FROM staff_internal_alerts WHERE id = %s LIMIT 1", (row_id,))
            return cursor.fetchone(), True

    @staticmethod
    def record_activity_history(
        conn,
        *,
        entity_type: str,
        entity_id: int,
        actor_admin_id: int | None,
        action: str,
        previous_value: str | None = None,
        new_value: str | None = None,
    ) -> int:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO request_activity_history (
                    entity_type, entity_id, actor_admin_id, action, previous_value, new_value
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    entity_type,
                    entity_id,
                    actor_admin_id,
                    action[:64],
                    previous_value[:255] if previous_value is not None else None,
                    new_value[:255] if new_value is not None else None,
                ),
            )
            return int(cursor.lastrowid)

    @staticmethod
    def list_activity_history(conn, *, entity_type: str, entity_id: int) -> list[dict]:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT h.id,
                       h.entity_type,
                       h.entity_id,
                       h.actor_admin_id,
                       u.full_name AS actor_name,
                       u.role AS actor_role,
                       h.action,
                       h.previous_value,
                       h.new_value,
                       h.created_at
                FROM request_activity_history h
                LEFT JOIN admin_users u ON u.id = h.actor_admin_id
                WHERE h.entity_type = %s AND h.entity_id = %s
                ORDER BY h.created_at ASC, h.id ASC
                """,
                (entity_type, entity_id),
            )
            return list(cursor.fetchall() or [])

    @staticmethod
    def create_internal_note(
        conn,
        *,
        entity_type: str,
        entity_id: int,
        author_admin_id: int,
        note_text: str,
    ) -> dict:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO staff_internal_notes (entity_type, entity_id, author_admin_id, note_text)
                VALUES (%s, %s, %s, %s)
                """,
                (entity_type, entity_id, author_admin_id, note_text),
            )
            note_id = int(cursor.lastrowid)
            cursor.execute(
                """
                SELECT n.id,
                       n.entity_type,
                       n.entity_id,
                       n.author_admin_id,
                       u.full_name AS author_name,
                       u.role AS author_role,
                       n.note_text,
                       n.created_at,
                       n.updated_at
                FROM staff_internal_notes n
                INNER JOIN admin_users u ON u.id = n.author_admin_id
                WHERE n.id = %s
                LIMIT 1
                """,
                (note_id,),
            )
            return cursor.fetchone()

    @staticmethod
    def list_internal_notes(conn, *, entity_type: str, entity_id: int) -> list[dict]:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT n.id,
                       n.entity_type,
                       n.entity_id,
                       n.author_admin_id,
                       u.full_name AS author_name,
                       u.role AS author_role,
                       n.note_text,
                       n.created_at,
                       n.updated_at
                FROM staff_internal_notes n
                INNER JOIN admin_users u ON u.id = n.author_admin_id
                WHERE n.entity_type = %s AND n.entity_id = %s
                ORDER BY n.created_at ASC, n.id ASC
                """,
                (entity_type, entity_id),
            )
            return list(cursor.fetchall() or [])

    @staticmethod
    def get_special_request_by_id(conn, request_id: int) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT sr.*,
                       ev.title AS event_title,
                       ev.event_code,
                       att.registration_code,
                       att.full_name AS attendee_name,
                       att.email AS attendee_email,
                       staff.full_name AS assigned_staff_name,
                       staff.email AS assigned_staff_email,
                       staff.role AS assigned_staff_role,
                       rev.full_name AS reviewed_by_name
                FROM special_requests sr
                INNER JOIN events ev ON ev.id = sr.event_id
                LEFT JOIN attendees att ON att.id = sr.attendee_id
                LEFT JOIN admin_users staff ON staff.id = sr.assigned_staff_id
                LEFT JOIN admin_users rev ON rev.id = sr.reviewed_by
                WHERE sr.id = %s
                LIMIT 1
                """,
                (request_id,),
            )
            return cursor.fetchone()

    @staticmethod
    def list_special_requests_paginated(conn, filters: dict) -> tuple[list[dict], int]:
        where_clauses = []
        params: list = []

        if filters.get('scoped_event_id') is not None:
            where_clauses.append('sr.event_id = %s')
            params.append(filters['scoped_event_id'])

        if filters.get('event_id') is not None:
            where_clauses.append('sr.event_id = %s')
            params.append(filters['event_id'])

        if filters.get('status'):
            where_clauses.append('sr.status = %s')
            params.append(filters['status'])

        if filters.get('request_type'):
            where_clauses.append('sr.request_type = %s')
            params.append(filters['request_type'])

        if filters.get('priority'):
            where_clauses.append('sr.priority = %s')
            params.append(filters['priority'])

        assigned_filter = filters.get('assigned_staff_id')
        if assigned_filter == 'unassigned':
            where_clauses.append('sr.assigned_staff_id IS NULL')
        elif assigned_filter is not None:
            where_clauses.append('sr.assigned_staff_id = %s')
            params.append(int(assigned_filter))

        if filters.get('search'):
            like = f"%{filters['search']}%"
            where_clauses.append(
                '(sr.request_reference LIKE %s OR sr.description LIKE %s OR sr.requester_email LIKE %s OR att.full_name LIKE %s OR att.registration_code LIKE %s)'
            )
            params.extend([like, like, like, like, like])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ''

        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT COUNT(*) AS total
                FROM special_requests sr
                LEFT JOIN attendees att ON att.id = sr.attendee_id
                {where_sql}
                """,
                tuple(params),
            )
            total = int((cursor.fetchone() or {}).get('total') or 0)

            page = int(filters.get('page', 1))
            page_size = int(filters.get('page_size', 20))
            offset = (page - 1) * page_size

            cursor.execute(
                f"""
                SELECT sr.id,
                       sr.request_reference,
                       sr.event_id,
                       ev.title AS event_title,
                       ev.event_code,
                       sr.attendee_id,
                       att.registration_code,
                       att.full_name AS attendee_name,
                       sr.requester_email,
                       sr.request_type,
                       sr.requirement_category,
                       sr.description,
                       sr.original_request_text,
                       sr.source_channel,
                       sr.source_reference,
                       sr.ai_confidence,
                       sr.priority,
                       sr.status,
                       sr.coordinator_notes,
                       sr.assigned_staff_id,
                       staff.full_name AS assigned_staff_name,
                       staff.role AS assigned_staff_role,
                       sr.analysis_id,
                       sr.reviewed_by,
                       sr.reviewed_at,
                       sr.created_at,
                       sr.updated_at
                FROM special_requests sr
                INNER JOIN events ev ON ev.id = sr.event_id
                LEFT JOIN attendees att ON att.id = sr.attendee_id
                LEFT JOIN admin_users staff ON staff.id = sr.assigned_staff_id
                {where_sql}
                ORDER BY FIELD(sr.priority, 'URGENT', 'HIGH', 'MEDIUM', 'LOW'), sr.created_at DESC, sr.id DESC
                LIMIT %s OFFSET %s
                """,
                tuple([*params, page_size, offset]),
            )
            rows = list(cursor.fetchall() or [])
            return rows, total

    @staticmethod
    def update_special_request_assignment(
        conn,
        request_id: int,
        *,
        assigned_staff_id: int | None,
        status: str | None = None,
    ) -> None:
        with conn.cursor() as cursor:
            if status is not None:
                cursor.execute(
                    """
                    UPDATE special_requests
                    SET assigned_staff_id = %s, status = %s
                    WHERE id = %s
                    """,
                    (assigned_staff_id, status, request_id),
                )
            else:
                cursor.execute(
                    """
                    UPDATE special_requests
                    SET assigned_staff_id = %s
                    WHERE id = %s
                    """,
                    (assigned_staff_id, request_id),
                )

    @staticmethod
    def update_special_request_status(
        conn,
        request_id: int,
        *,
        status: str,
        reviewed_by: int,
        coordinator_notes: str | None = None,
    ) -> None:
        with conn.cursor() as cursor:
            if coordinator_notes is not None:
                cursor.execute(
                    """
                    UPDATE special_requests
                    SET status = %s,
                        reviewed_by = %s,
                        reviewed_at = UTC_TIMESTAMP(),
                        coordinator_notes = %s
                    WHERE id = %s
                    """,
                    (status, reviewed_by, coordinator_notes, request_id),
                )
            else:
                cursor.execute(
                    """
                    UPDATE special_requests
                    SET status = %s,
                        reviewed_by = %s,
                        reviewed_at = UTC_TIMESTAMP()
                    WHERE id = %s
                    """,
                    (status, reviewed_by, request_id),
                )

    @staticmethod
    def get_escalation_by_id(conn, escalation_id: int) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT e.*,
                       ev.title AS event_title,
                       ev.event_code,
                       att.registration_code,
                       att.full_name AS attendee_name,
                       att.email AS attendee_email,
                       staff.full_name AS assigned_staff_name,
                       staff.email AS assigned_staff_email,
                       staff.role AS assigned_staff_role
                FROM escalations e
                INNER JOIN events ev ON ev.id = e.event_id
                LEFT JOIN attendees att ON att.id = e.attendee_id
                LEFT JOIN admin_users staff ON staff.id = e.assigned_to
                WHERE e.id = %s
                LIMIT 1
                """,
                (escalation_id,),
            )
            return cursor.fetchone()

    @staticmethod
    def list_escalations_paginated(conn, filters: dict) -> tuple[list[dict], int]:
        where_clauses = []
        params: list = []

        if filters.get('scoped_event_id') is not None:
            where_clauses.append('e.event_id = %s')
            params.append(filters['scoped_event_id'])

        if filters.get('event_id') is not None:
            where_clauses.append('e.event_id = %s')
            params.append(filters['event_id'])

        if filters.get('status'):
            where_clauses.append('e.status = %s')
            params.append(filters['status'])

        if filters.get('question_category'):
            where_clauses.append('e.question_category = %s')
            params.append(filters['question_category'])

        assigned_filter = filters.get('assigned_to')
        if assigned_filter == 'unassigned':
            where_clauses.append('e.assigned_to IS NULL')
        elif assigned_filter is not None:
            where_clauses.append('e.assigned_to = %s')
            params.append(int(assigned_filter))

        if filters.get('search'):
            like = f"%{filters['search']}%"
            where_clauses.append(
                '(e.escalation_reference LIKE %s OR e.user_question LIKE %s OR e.escalation_reason LIKE %s OR e.requester_email LIKE %s OR e.session_id LIKE %s)'
            )
            params.extend([like, like, like, like, like])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ''

        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT COUNT(*) AS total
                FROM escalations e
                {where_sql}
                """,
                tuple(params),
            )
            total = int((cursor.fetchone() or {}).get('total') or 0)

            page = int(filters.get('page', 1))
            page_size = int(filters.get('page_size', 20))
            offset = (page - 1) * page_size

            cursor.execute(
                f"""
                SELECT e.id,
                       e.escalation_reference,
                       e.event_id,
                       ev.title AS event_title,
                       ev.event_code,
                       e.attendee_id,
                       att.registration_code,
                       att.full_name AS attendee_name,
                       e.session_id,
                       e.requester_email,
                       e.user_question,
                       e.question_category,
                       e.escalation_reason,
                       e.ai_confidence,
                       e.status,
                       e.resolution_notes,
                       e.assigned_to,
                       staff.full_name AS assigned_staff_name,
                       staff.role AS assigned_staff_role,
                       e.resolved_at,
                       e.created_at,
                       e.updated_at
                FROM escalations e
                INNER JOIN events ev ON ev.id = e.event_id
                LEFT JOIN attendees att ON att.id = e.attendee_id
                LEFT JOIN admin_users staff ON staff.id = e.assigned_to
                {where_sql}
                ORDER BY e.created_at DESC, e.id DESC
                LIMIT %s OFFSET %s
                """,
                tuple([*params, page_size, offset]),
            )
            rows = list(cursor.fetchall() or [])
            return rows, total

    @staticmethod
    def update_escalation_assignment(
        conn,
        escalation_id: int,
        *,
        assigned_to: int | None,
        status: str | None = None,
    ) -> None:
        with conn.cursor() as cursor:
            if status is not None:
                cursor.execute(
                    """
                    UPDATE escalations
                    SET assigned_to = %s, status = %s
                    WHERE id = %s
                    """,
                    (assigned_to, status, escalation_id),
                )
            else:
                cursor.execute(
                    """
                    UPDATE escalations
                    SET assigned_to = %s
                    WHERE id = %s
                    """,
                    (assigned_to, escalation_id),
                )

    @staticmethod
    def update_escalation_status(
        conn,
        escalation_id: int,
        *,
        status: str,
        resolution_notes: str | None = None,
    ) -> None:
        is_terminal_resolved = status in ('ANSWERED', 'RESOLVED', 'CLOSED', 'DISMISSED')
        with conn.cursor() as cursor:
            if resolution_notes is not None:
                cursor.execute(
                    """
                    UPDATE escalations
                    SET status = %s,
                        resolution_notes = %s,
                        resolved_at = CASE WHEN %s THEN COALESCE(resolved_at, UTC_TIMESTAMP()) ELSE resolved_at END
                    WHERE id = %s
                    """,
                    (status, resolution_notes, is_terminal_resolved, escalation_id),
                )
            else:
                cursor.execute(
                    """
                    UPDATE escalations
                    SET status = %s,
                        resolved_at = CASE WHEN %s THEN COALESCE(resolved_at, UTC_TIMESTAMP()) ELSE resolved_at END
                    WHERE id = %s
                    """,
                    (status, is_terminal_resolved, escalation_id),
                )

    @staticmethod
    def list_internal_alerts(
        conn,
        *,
        scoped_event_id: int | None = None,
        event_id: int | None = None,
        is_read: bool | None = None,
        limit: int = 50,
    ) -> list[dict]:
        where_clauses = []
        params: list = []

        if scoped_event_id is not None:
            where_clauses.append('a.event_id = %s')
            params.append(scoped_event_id)
        if event_id is not None:
            where_clauses.append('a.event_id = %s')
            params.append(event_id)
        if is_read is not None:
            where_clauses.append('a.is_read = %s')
            params.append(bool(is_read))

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ''

        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT a.id,
                       a.event_id,
                       ev.title AS event_title,
                       a.entity_type,
                       a.entity_id,
                       a.target_role,
                       a.target_admin_id,
                       u.full_name AS target_admin_name,
                       a.title,
                       a.is_read,
                       a.created_at
                FROM staff_internal_alerts a
                INNER JOIN events ev ON ev.id = a.event_id
                LEFT JOIN admin_users u ON u.id = a.target_admin_id
                {where_sql}
                ORDER BY a.is_read ASC, a.created_at DESC, a.id DESC
                LIMIT %s
                """,
                tuple([*params, limit]),
            )
            return list(cursor.fetchall() or [])

    @staticmethod
    def get_internal_alert_by_id(conn, alert_id: int) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM staff_internal_alerts WHERE id = %s LIMIT 1",
                (alert_id,),
            )
            return cursor.fetchone()

    @staticmethod
    def mark_internal_alert_read(conn, alert_id: int) -> None:
        with conn.cursor() as cursor:
            cursor.execute(
                "UPDATE staff_internal_alerts SET is_read = TRUE WHERE id = %s",
                (alert_id,),
            )

    @staticmethod
    def get_routing_aggregates(conn, *, scoped_event_id: int | None = None) -> dict:
        where_sr = 'WHERE event_id = %s' if scoped_event_id is not None else ''
        where_esc = 'WHERE event_id = %s' if scoped_event_id is not None else ''
        where_alert = 'WHERE event_id = %s' if scoped_event_id is not None else ''
        params = (scoped_event_id,) if scoped_event_id is not None else ()

        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT
                    COUNT(*) AS total_special_requests,
                    SUM(CASE WHEN assigned_staff_id IS NULL THEN 1 ELSE 0 END) AS unassigned_requests,
                    SUM(CASE WHEN status IN ('PENDING', 'PENDING_REVIEW', 'UNASSIGNED', 'IN_REVIEW') THEN 1 ELSE 0 END) AS pending_requests,
                    SUM(CASE WHEN status IN ('ASSIGNED', 'IN_PROGRESS', 'AWAITING_ATTENDEE') THEN 1 ELSE 0 END) AS in_progress_requests,
                    SUM(CASE WHEN status IN ('RESOLVED', 'CLOSED', 'FULFILLED', 'APPROVED') THEN 1 ELSE 0 END) AS resolved_requests
                FROM special_requests
                {where_sr}
                """,
                params,
            )
            sr = cursor.fetchone() or {}

            cursor.execute(
                f"""
                SELECT
                    COUNT(*) AS total_escalations,
                    SUM(CASE WHEN status IN ('OPEN', 'UNANSWERED', 'PENDING_ASSIGNMENT', 'ASSIGNED', 'IN_PROGRESS', 'AWAITING_CLARIFICATION') THEN 1 ELSE 0 END) AS open_escalations,
                    SUM(CASE WHEN status IN ('ANSWERED', 'RESOLVED', 'CLOSED', 'DISMISSED') THEN 1 ELSE 0 END) AS resolved_escalations
                FROM escalations
                {where_esc}
                """,
                params,
            )
            esc = cursor.fetchone() or {}

            cursor.execute(
                f"""
                SELECT COUNT(*) AS unread_alerts
                FROM staff_internal_alerts
                {where_alert + ' AND is_read = FALSE' if where_alert else 'WHERE is_read = FALSE'}
                """,
                params,
            )
            al = cursor.fetchone() or {}

            return {
                'total_special_requests': int(sr.get('total_special_requests') or 0),
                'unassigned_requests': int(sr.get('unassigned_requests') or 0),
                'pending_requests': int(sr.get('pending_requests') or 0),
                'in_progress_requests': int(sr.get('in_progress_requests') or 0),
                'resolved_requests': int(sr.get('resolved_requests') or 0),
                'total_escalations': int(esc.get('total_escalations') or 0),
                'open_escalations': int(esc.get('open_escalations') or 0),
                'resolved_escalations': int(esc.get('resolved_escalations') or 0),
                'unread_alerts': int(al.get('unread_alerts') or 0),
            }
