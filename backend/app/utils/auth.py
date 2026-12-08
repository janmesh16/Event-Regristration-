from functools import wraps
import hashlib
import secrets
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from flask import current_app, g, request
import pymysql
from app.db import get_db_connection
from app.models.admin_user import AdminUserModel
from app.utils.errors import AuthenticationError, AuthorizationError, DatabaseOperationError

_password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """Hash a password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(stored_hash: str, plain_password: str) -> bool:
    """Verify a password against an Argon2id hash safely."""
    if not stored_hash or not plain_password:
        return False
    try:
        return _password_hasher.verify(stored_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()


ALL_ADMIN_ROLES = ('COORDINATOR', 'SUPER_ADMIN', 'EVENT_STAFF')


def assert_event_access(admin: dict, event_id: int | None) -> None:
    """Ensure event-scoped users (such as EVENT_STAFF) only access their assigned event."""
    if not admin:
        raise AuthenticationError()
    scoped_event_id = admin.get('assigned_event_id')
    if scoped_event_id is not None and event_id is not None and int(scoped_event_id) != int(event_id):
        raise AuthorizationError(
            'You are not authorized to access records outside your assigned event.',
            code='EVENT_SCOPE_FORBIDDEN',
        )


def require_admin(
    allowed_roles: tuple[str, ...] = ('COORDINATOR', 'SUPER_ADMIN'),
    *,
    check_csrf: bool = False,
):
    """
    Protect administrative endpoints via HttpOnly session cookie verification,
    server-side revocation/expiration checks, RBAC enforcement, and optional CSRF validation.
    """

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            cookie_name = current_app.config.get(
                'ADMIN_SESSION_COOKIE_NAME', 'eventflow_admin_session'
            )
            raw_token = request.cookies.get(cookie_name)
            if not raw_token:
                raise AuthenticationError(
                    'Administrator authentication is required.',
                    code='AUTH_REQUIRED',
                )

            token_hash = hash_session_token(raw_token)
            conn = None
            try:
                conn = get_db_connection(current_app.config['DB_PARAMS'])
                session_row = AdminUserModel.get_active_session_by_token_hash(conn, token_hash)
            except pymysql.Error as exc:
                raise DatabaseOperationError() from exc
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

            if not session_row:
                raise AuthenticationError(
                    'Your administrator session is invalid or has expired.',
                    code='INVALID_SESSION',
                )

            if not session_row.get('is_active'):
                raise AuthorizationError(
                    'This administrator account is disabled.',
                    code='ACCOUNT_DISABLED',
                )

            if session_row.get('role') not in allowed_roles:
                raise AuthorizationError(
                    'Insufficient permissions for this resource.',
                    code='INSUFFICIENT_ROLE',
                )

            if check_csrf:
                header_csrf = request.headers.get('X-CSRF-Token', '')
                expected_csrf = session_row.get('csrf_token', '')
                if not header_csrf or not expected_csrf or not secrets.compare_digest(
                    header_csrf, expected_csrf
                ):
                    raise AuthorizationError(
                        'Missing or invalid CSRF token.',
                        code='CSRF_INVALID',
                    )

            g.current_admin = {
                'id': int(session_row['admin_user_id']),
                'username': session_row['username'],
                'email': session_row['admin_email'],
                'full_name': session_row['full_name'],
                'role': session_row['role'],
                'assigned_event_id': int(session_row['assigned_event_id'])
                if session_row.get('assigned_event_id') is not None
                else None,
            }
            g.admin_session = {
                'session_id': int(session_row['session_id']),
                'csrf_token': session_row['csrf_token'],
                'expires_at': session_row['expires_at'],
            }
            return fn(*args, **kwargs)

        return wrapper

    return decorator
