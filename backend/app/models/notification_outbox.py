import json
import uuid
import pymysql


class NotificationOutboxModel:
    """Data-access layer for `notification_logs` outbox and `notification_attempts` audit history."""

    @staticmethod
    def enqueue_idempotent(
        conn,
        *,
        event_id: int,
        attendee_id: int | None,
        request_id: int | None,
        escalation_id: int | None,
        recipient_email: str,
        notification_type: str,
        channel: str = 'EMAIL',
        subject: str,
        template_name: str,
        payload_summary: dict,
        idempotency_key: str,
        max_retries: int = 3,
    ) -> tuple[dict, bool]:
        """Insert a notification outbox row idempotently. Returns (row, created)."""
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT * FROM notification_logs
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
                    INSERT INTO notification_logs (
                        notification_reference, event_id, attendee_id, request_id, escalation_id,
                        recipient_email, notification_type, channel, subject, template_name,
                        payload_summary, delivery_status, idempotency_key, retry_count, max_retries
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s, 0, %s)
                    """,
                    (
                        temp_ref,
                        event_id,
                        attendee_id,
                        request_id,
                        escalation_id,
                        recipient_email,
                        notification_type,
                        channel,
                        subject[:255],
                        template_name[:120],
                        json.dumps(payload_summary),
                        idempotency_key,
                        int(max_retries),
                    ),
                )
            except pymysql.err.IntegrityError as exc:
                if exc.args and exc.args[0] == 1062:
                    cursor.execute(
                        "SELECT * FROM notification_logs WHERE idempotency_key = %s LIMIT 1",
                        (idempotency_key,),
                    )
                    dup = cursor.fetchone()
                    if dup:
                        return dup, False
                raise

            row_id = int(cursor.lastrowid)
            formatted_ref = f'NTF-{row_id:05d}'
            cursor.execute(
                "UPDATE notification_logs SET notification_reference = %s WHERE id = %s",
                (formatted_ref, row_id),
            )
            cursor.execute("SELECT * FROM notification_logs WHERE id = %s LIMIT 1", (row_id,))
            return cursor.fetchone(), True

    @staticmethod
    def claim_for_processing(
        conn,
        notification_id: int,
        *,
        allow_manual_retry: bool = False,
    ) -> tuple[dict | None, bool]:
        """
        Atomically claim a notification row for delivery using `FOR UPDATE`.
        Prevents concurrent workers or duplicate retries from double-sending.
        """
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT * FROM notification_logs
                WHERE id = %s
                LIMIT 1
                FOR UPDATE
                """,
                (notification_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None, False

            status = row['delivery_status']
            if status in ('sent', 'cancelled', 'processing'):
                return row, False
            if status == 'failed' and not allow_manual_retry:
                return row, False
            if allow_manual_retry and int(row.get('retry_count') or 0) >= int(row.get('max_retries') or 3):
                return row, False

            cursor.execute(
                """
                UPDATE notification_logs
                SET delivery_status = 'processing',
                    last_attempt_at = UTC_TIMESTAMP()
                WHERE id = %s
                """,
                (notification_id,),
            )
            cursor.execute("SELECT * FROM notification_logs WHERE id = %s LIMIT 1", (notification_id,))
            return cursor.fetchone(), True

    @staticmethod
    def mark_sent(
        conn,
        notification_id: int,
        *,
        provider_name: str,
        provider_message_id: str,
        attempt_number: int,
    ) -> None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE notification_logs
                SET delivery_status = 'sent',
                    provider_name = %s,
                    provider_message_id = %s,
                    sent_at = UTC_TIMESTAMP(),
                    error_message = NULL,
                    last_error_code = NULL,
                    next_retry_at = NULL
                WHERE id = %s
                """,
                (provider_name[:40], provider_message_id[:255], notification_id),
            )
            cursor.execute(
                """
                INSERT INTO notification_attempts (
                    notification_id, attempt_number, provider_name, attempt_status, provider_message_id
                )
                VALUES (%s, %s, %s, 'sent', %s)
                """,
                (notification_id, attempt_number, provider_name[:40], provider_message_id[:255]),
            )

    @staticmethod
    def mark_delivery_failure(
        conn,
        notification_id: int,
        *,
        provider_name: str,
        error_code: str,
        error_message: str,
        is_transient: bool,
        current_retry_count: int,
        max_retries: int,
        attempt_number: int,
    ) -> str:
        """
        Classify provider failure into `retry_scheduled` (with exponential backoff) or terminal `failed`.
        Returns the resulting delivery_status.
        """
        next_retry_count = int(current_retry_count) + 1
        can_retry = bool(is_transient) and next_retry_count < int(max_retries)
        target_status = 'retry_scheduled' if can_retry else 'failed'
        backoff_seconds = min(3600, 30 * (2 ** max(0, next_retry_count - 1))) if can_retry else None

        with conn.cursor() as cursor:
            if can_retry:
                cursor.execute(
                    """
                    UPDATE notification_logs
                    SET delivery_status = 'retry_scheduled',
                        provider_name = %s,
                        retry_count = %s,
                        next_retry_at = DATE_ADD(UTC_TIMESTAMP(), INTERVAL %s SECOND),
                        last_error_code = %s,
                        error_message = %s
                    WHERE id = %s
                    """,
                    (
                        provider_name[:40],
                        next_retry_count,
                        backoff_seconds,
                        error_code[:64],
                        error_message[:500],
                        notification_id,
                    ),
                )
            else:
                cursor.execute(
                    """
                    UPDATE notification_logs
                    SET delivery_status = 'failed',
                        provider_name = %s,
                        retry_count = %s,
                        next_retry_at = NULL,
                        last_error_code = %s,
                        error_message = %s
                    WHERE id = %s
                    """,
                    (
                        provider_name[:40],
                        next_retry_count,
                        error_code[:64],
                        error_message[:500],
                        notification_id,
                    ),
                )

            cursor.execute(
                """
                INSERT INTO notification_attempts (
                    notification_id, attempt_number, provider_name, attempt_status, error_code, error_message
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    notification_id,
                    attempt_number,
                    provider_name[:40],
                    target_status,
                    error_code[:64],
                    error_message[:500],
                ),
            )
            return target_status

    @staticmethod
    def find_due_notification_ids(conn, *, limit: int = 25) -> list[int]:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id
                FROM notification_logs
                WHERE delivery_status = 'pending'
                   OR (
                       delivery_status = 'retry_scheduled'
                       AND retry_count < max_retries
                       AND (next_retry_at IS NULL OR next_retry_at <= UTC_TIMESTAMP())
                   )
                ORDER BY created_at ASC, id ASC
                LIMIT %s
                """,
                (int(limit),),
            )
            return [int(r['id']) for r in (cursor.fetchall() or [])]

    @staticmethod
    def get_by_id(conn, notification_id: int) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT n.*,
                       ev.title AS event_title,
                       ev.event_code,
                       att.registration_code,
                       att.full_name AS attendee_name,
                       sr.request_reference,
                       esc.escalation_reference
                FROM notification_logs n
                INNER JOIN events ev ON ev.id = n.event_id
                LEFT JOIN attendees att ON att.id = n.attendee_id
                LEFT JOIN special_requests sr ON sr.id = n.request_id
                LEFT JOIN escalations esc ON esc.id = n.escalation_id
                WHERE n.id = %s
                LIMIT 1
                """,
                (notification_id,),
            )
            return cursor.fetchone()

    @staticmethod
    def list_attempts(conn, notification_id: int) -> list[dict]:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, notification_id, attempt_number, provider_name,
                       attempt_status, provider_message_id, error_code, error_message, attempted_at
                FROM notification_attempts
                WHERE notification_id = %s
                ORDER BY attempt_number ASC, id ASC
                """,
                (notification_id,),
            )
            return list(cursor.fetchall() or [])

    @staticmethod
    def list_paginated(conn, filters: dict) -> tuple[list[dict], int]:
        where_clauses = []
        params: list = []

        if filters.get('scoped_event_id') is not None:
            where_clauses.append('n.event_id = %s')
            params.append(filters['scoped_event_id'])
        if filters.get('event_id') is not None:
            where_clauses.append('n.event_id = %s')
            params.append(filters['event_id'])
        if filters.get('notification_type'):
            where_clauses.append('n.notification_type = %s')
            params.append(filters['notification_type'])
        if filters.get('delivery_status'):
            where_clauses.append('n.delivery_status = %s')
            params.append(filters['delivery_status'])
        if filters.get('date_from'):
            where_clauses.append('n.created_at >= %s')
            params.append(f"{filters['date_from']} 00:00:00")
        if filters.get('date_to'):
            where_clauses.append('n.created_at <= %s')
            params.append(f"{filters['date_to']} 23:59:59")
        if filters.get('search'):
            like = f"%{filters['search']}%"
            where_clauses.append(
                '(n.notification_reference LIKE %s OR n.subject LIKE %s OR n.recipient_email LIKE %s OR att.registration_code LIKE %s OR sr.request_reference LIKE %s OR esc.escalation_reference LIKE %s)'
            )
            params.extend([like, like, like, like, like, like])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ''

        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT COUNT(*) AS total
                FROM notification_logs n
                LEFT JOIN attendees att ON att.id = n.attendee_id
                LEFT JOIN special_requests sr ON sr.id = n.request_id
                LEFT JOIN escalations esc ON esc.id = n.escalation_id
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
                SELECT n.id,
                       n.notification_reference,
                       n.event_id,
                       ev.title AS event_title,
                       ev.event_code,
                       n.attendee_id,
                       att.registration_code,
                       n.request_id,
                       sr.request_reference,
                       n.escalation_id,
                       esc.escalation_reference,
                       n.recipient_email,
                       n.notification_type,
                       n.channel,
                       n.subject,
                       n.template_name,
                       n.delivery_status,
                       n.provider_name,
                       n.provider_message_id,
                       n.retry_count,
                       n.max_retries,
                       n.next_retry_at,
                       n.last_error_code,
                       n.error_message,
                       n.sent_at,
                       n.last_attempt_at,
                       n.created_at,
                       n.updated_at
                FROM notification_logs n
                INNER JOIN events ev ON ev.id = n.event_id
                LEFT JOIN attendees att ON att.id = n.attendee_id
                LEFT JOIN special_requests sr ON sr.id = n.request_id
                LEFT JOIN escalations esc ON esc.id = n.escalation_id
                {where_sql}
                ORDER BY n.created_at DESC, n.id DESC
                LIMIT %s OFFSET %s
                """,
                tuple([*params, page_size, offset]),
            )
            return list(cursor.fetchall() or []), total

    @staticmethod
    def get_summary_counts(conn, *, scoped_event_id: int | None = None) -> dict:
        where_sql = 'WHERE event_id = %s' if scoped_event_id is not None else ''
        params = (scoped_event_id,) if scoped_event_id is not None else ()
        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT
                    COUNT(*) AS total_notifications,
                    SUM(CASE WHEN delivery_status IN ('pending', 'processing') THEN 1 ELSE 0 END) AS pending_notifications,
                    SUM(CASE WHEN delivery_status = 'sent' THEN 1 ELSE 0 END) AS sent_notifications,
                    SUM(CASE WHEN delivery_status = 'failed' THEN 1 ELSE 0 END) AS failed_notifications,
                    SUM(CASE WHEN delivery_status = 'retry_scheduled' THEN 1 ELSE 0 END) AS retry_scheduled_notifications,
                    SUM(CASE WHEN delivery_status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled_notifications
                FROM notification_logs
                {where_sql}
                """,
                params,
            )
            row = cursor.fetchone() or {}
            return {
                'total_notifications': int(row.get('total_notifications') or 0),
                'pending_notifications': int(row.get('pending_notifications') or 0),
                'sent_notifications': int(row.get('sent_notifications') or 0),
                'failed_notifications': int(row.get('failed_notifications') or 0),
                'retry_scheduled_notifications': int(row.get('retry_scheduled_notifications') or 0),
                'cancelled_notifications': int(row.get('cancelled_notifications') or 0),
            }
