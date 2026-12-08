from datetime import datetime, timedelta, timezone
import pymysql
from app.db import db_transaction
from app.models.admin_user import AdminUserModel
from app.utils.auth import (
    generate_csrf_token,
    generate_session_token,
    hash_session_token,
    verify_password,
)
from app.utils.errors import AuthenticationError, AuthorizationError, DatabaseOperationError
from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


def authenticate_admin(
    db_params: dict,
    *,
    email: str,
    password: str,
    session_ttl_minutes: int,
) -> dict:
    """
    Verify administrator credentials via Argon2id and create a server-side session
    backing an HttpOnly cookie + CSRF token.
    """
    try:
        with db_transaction(db_params) as conn:
            admin = AdminUserModel.find_by_email(conn, email)
            if not admin or not verify_password(admin.get('password_hash', ''), password):
                logger.warning('Failed admin login attempt')
                raise AuthenticationError(
                    'Invalid administrator email or password.',
                    code='INVALID_CREDENTIALS',
                )

            if not admin.get('is_active'):
                logger.warning('Disabled admin login attempt admin_id=%s', admin['id'])
                raise AuthorizationError(
                    'This administrator account is currently disabled.',
                    code='ACCOUNT_DISABLED',
                )

            raw_token = generate_session_token()
            token_hash = hash_session_token(raw_token)
            csrf_token = generate_csrf_token()
            expires_at_dt = datetime.now(timezone.utc) + timedelta(minutes=session_ttl_minutes)
            expires_at_mysql = expires_at_dt.replace(tzinfo=None).strftime('%Y-%m-%d %H:%M:%S')

            AdminUserModel.create_session(
                conn,
                admin_user_id=int(admin['id']),
                token_hash=token_hash,
                csrf_token=csrf_token,
                expires_at=expires_at_mysql,
            )
            AdminUserModel.update_last_login(conn, int(admin['id']))

            logger.info('Admin login succeeded admin_id=%s role=%s', admin['id'], admin['role'])

            return {
                'raw_session_token': raw_token,
                'csrf_token': csrf_token,
                'expires_at': expires_at_dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
                'admin': {
                    'id': int(admin['id']),
                    'username': admin['username'],
                    'email': admin['email'],
                    'full_name': admin['full_name'],
                    'role': admin['role'],
                    'assigned_event_id': int(admin['assigned_event_id'])
                    if admin.get('assigned_event_id') is not None
                    else None,
                },
            }
    except (AuthenticationError, AuthorizationError):
        raise
    except pymysql.Error as exc:
        logger.error('Database error during admin login error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc


def logout_admin_session(db_params: dict, session_id: int) -> None:
    """Revoke active administrator session in MySQL."""
    try:
        with db_transaction(db_params) as conn:
            AdminUserModel.revoke_session(conn, session_id)
            logger.info('Admin session revoked session_id=%s', session_id)
    except pymysql.Error as exc:
        logger.error('Database error during admin logout error_type=%s', type(exc).__name__)
        raise DatabaseOperationError() from exc
