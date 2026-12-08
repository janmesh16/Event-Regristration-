class AdminUserModel:
    """Data-access operations for `admin_users` and `admin_sessions`."""

    @staticmethod
    def find_by_email(conn, normalized_email: str) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, username, email, full_name, password_hash, role, assigned_event_id, is_active, last_login_at
                FROM admin_users
                WHERE email = %s
                LIMIT 1
                """,
                (normalized_email,),
            )
            return cursor.fetchone()

    @staticmethod
    def find_by_id(conn, admin_id: int) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, username, email, full_name, role, assigned_event_id, is_active
                FROM admin_users
                WHERE id = %s
                LIMIT 1
                """,
                (admin_id,),
            )
            return cursor.fetchone()

    @staticmethod
    def list_staff_users(conn, *, event_id: int | None = None) -> list[dict]:
        with conn.cursor() as cursor:
            if event_id is not None:
                cursor.execute(
                    """
                    SELECT id, username, email, full_name, role, assigned_event_id
                    FROM admin_users
                    WHERE is_active = TRUE
                      AND (assigned_event_id IS NULL OR assigned_event_id = %s)
                    ORDER BY FIELD(role, 'SUPER_ADMIN', 'COORDINATOR', 'EVENT_STAFF'), full_name ASC
                    """,
                    (event_id,),
                )
            else:
                cursor.execute(
                    """
                    SELECT id, username, email, full_name, role, assigned_event_id
                    FROM admin_users
                    WHERE is_active = TRUE
                    ORDER BY FIELD(role, 'SUPER_ADMIN', 'COORDINATOR', 'EVENT_STAFF'), full_name ASC
                    """
                )
            return list(cursor.fetchall() or [])

    @staticmethod
    def upsert_admin_user(
        conn,
        *,
        username: str,
        email: str,
        full_name: str,
        password_hash: str,
        role: str = 'SUPER_ADMIN',
        assigned_event_id: int | None = None,
    ) -> dict:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO admin_users (username, email, full_name, password_hash, role, assigned_event_id, is_active)
                VALUES (%s, %s, %s, %s, %s, %s, TRUE)
                ON DUPLICATE KEY UPDATE
                    username = VALUES(username),
                    full_name = VALUES(full_name),
                    password_hash = VALUES(password_hash),
                    role = VALUES(role),
                    assigned_event_id = VALUES(assigned_event_id),
                    is_active = TRUE
                """,
                (username, email, full_name, password_hash, role, assigned_event_id),
            )
            cursor.execute(
                """
                SELECT id, username, email, full_name, role, assigned_event_id, is_active
                FROM admin_users
                WHERE email = %s
                LIMIT 1
                """,
                (email,),
            )
            return cursor.fetchone()

    @staticmethod
    def create_session(
        conn,
        *,
        admin_user_id: int,
        token_hash: str,
        csrf_token: str,
        expires_at,
    ) -> int:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO admin_sessions (admin_user_id, token_hash, csrf_token, expires_at)
                VALUES (%s, %s, %s, %s)
                """,
                (admin_user_id, token_hash, csrf_token, expires_at),
            )
            return int(cursor.lastrowid)

    @staticmethod
    def update_last_login(conn, admin_user_id: int) -> None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE admin_users
                SET last_login_at = UTC_TIMESTAMP()
                WHERE id = %s
                """,
                (admin_user_id,),
            )

    @staticmethod
    def get_active_session_by_token_hash(conn, token_hash: str) -> dict | None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT s.id AS session_id,
                       s.admin_user_id,
                       s.csrf_token,
                       s.expires_at,
                       u.username,
                       u.email AS admin_email,
                       u.full_name,
                       u.role,
                       u.assigned_event_id,
                       u.is_active
                FROM admin_sessions s
                INNER JOIN admin_users u ON u.id = s.admin_user_id
                WHERE s.token_hash = %s
                  AND s.revoked_at IS NULL
                  AND s.expires_at > UTC_TIMESTAMP()
                LIMIT 1
                """,
                (token_hash,),
            )
            return cursor.fetchone()

    @staticmethod
    def revoke_session(conn, session_id: int) -> None:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                UPDATE admin_sessions
                SET revoked_at = UTC_TIMESTAMP()
                WHERE id = %s AND revoked_at IS NULL
                """,
                (session_id,),
            )
