from datetime import datetime, timezone
import uuid
from flask import Flask, g, jsonify
from werkzeug.exceptions import HTTPException


class AppError(Exception):
    """Base application exception mapped to a standardized safe JSON error response."""

    def __init__(
        self,
        *,
        code: str,
        message: str,
        http_status: int,
        details: list[dict] | None = None,
        fields: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.details = details or []
        self.fields = fields or {}


class ValidationError(AppError):
    def __init__(
        self,
        message: str = 'Please correct the submitted information.',
        details: list[dict] | None = None,
        fields: dict[str, str] | None = None,
        code: str = 'VALIDATION_ERROR',
    ):
        super().__init__(
            code=code,
            message=message,
            http_status=400,
            details=details,
            fields=fields,
        )


class EventNotFoundError(AppError):
    def __init__(self, message: str = 'The requested event could not be found.'):
        super().__init__(
            code='EVENT_NOT_FOUND',
            message=message,
            http_status=404,
        )


class DuplicateRegistrationError(AppError):
    def __init__(
        self,
        message: str = 'An attendee with this email address is already registered for this event.',
    ):
        super().__init__(
            code='DUPLICATE_REGISTRATION',
            message=message,
            http_status=409,
            details=[{'field': 'email', 'issue': 'Already registered for this event'}],
            fields={'email': 'Already registered for this event'},
        )


class EventCapacityFullError(AppError):
    def __init__(
        self,
        message: str = 'Registration is closed because this event has reached its maximum capacity.',
    ):
        super().__init__(
            code='EVENT_CAPACITY_FULL',
            message=message,
            http_status=409,
        )


class EventUnavailableError(AppError):
    def __init__(
        self,
        message: str = 'This event is currently not accepting registrations.',
    ):
        super().__init__(
            code='REGISTRATION_CLOSED',
            message=message,
            http_status=409,
        )


class DatabaseOperationError(AppError):
    def __init__(self):
        super().__init__(
            code='INTERNAL_ERROR',
            message='Unable to process your request right now. Please try again shortly.',
            http_status=500,
        )


class AuthenticationError(AppError):
    def __init__(
        self,
        message: str = 'Authentication is required to access this resource.',
        code: str = 'AUTH_REQUIRED',
    ):
        super().__init__(
            code=code,
            message=message,
            http_status=401,
        )


class AuthorizationError(AppError):
    def __init__(
        self,
        message: str = 'You do not have permission to perform this action.',
        code: str = 'INSUFFICIENT_ROLE',
    ):
        super().__init__(
            code=code,
            message=message,
            http_status=403,
        )


class AttendeeNotFoundError(AppError):
    def __init__(self, message: str = 'The requested attendee record was not found.'):
        super().__init__(
            code='ATTENDEE_NOT_FOUND',
            message=message,
            http_status=404,
        )


class FaqNotFoundError(AppError):
    def __init__(self, message: str = 'The requested FAQ entry was not found.'):
        super().__init__(
            code='FAQ_NOT_FOUND',
            message=message,
            http_status=404,
        )


class RequestNotFoundError(AppError):
    def __init__(self, message: str = 'The requested special request record was not found.'):
        super().__init__(
            code='REQUEST_NOT_FOUND',
            message=message,
            http_status=404,
        )


class EscalationNotFoundError(AppError):
    def __init__(self, message: str = 'The requested escalation record was not found.'):
        super().__init__(
            code='ESCALATION_NOT_FOUND',
            message=message,
            http_status=404,
        )


class AnalysisNotFoundError(AppError):
    def __init__(self, message: str = 'The requested requirement analysis record was not found.'):
        super().__init__(
            code='ANALYSIS_NOT_FOUND',
            message=message,
            http_status=404,
        )


class InvalidStatusTransitionError(AppError):
    def __init__(self, message: str = 'The requested status transition is not permitted.'):
        super().__init__(
            code='INVALID_STATUS_TRANSITION',
            message=message,
            http_status=409,
        )


class NotificationNotFoundError(AppError):
    def __init__(self, message: str = 'The requested notification record was not found.'):
        super().__init__(
            code='NOTIFICATION_NOT_FOUND',
            message=message,
            http_status=404,
        )


class NotificationRetryNotAllowedError(AppError):
    def __init__(self, message: str = 'This notification cannot be retried.'):
        super().__init__(
            code='NOTIFICATION_RETRY_NOT_ALLOWED',
            message=message,
            http_status=409,
        )


class RateLimitExceededError(AppError):
    def __init__(
        self,
        message: str = 'Too many requests. Please wait a moment before trying again.',
    ):
        super().__init__(
            code='RATE_LIMIT_EXCEEDED',
            message=message,
            http_status=429,
        )


class AIServiceUnavailableError(AppError):
    def __init__(
        self,
        message: str = 'The AI FAQ assistant is currently unavailable. Please try again shortly or contact the event coordinator.',
        code: str = 'AI_SERVICE_UNAVAILABLE',
    ):
        super().__init__(
            code=code,
            message=message,
            http_status=503,
        )


def build_error_response(error: AppError):
    """Build consistent JSON error payload matching Phase 1 & Phase 3 API contracts."""
    request_id = getattr(g, 'request_id', None) or f'req_{uuid.uuid4().hex[:8]}'
    error_body = {
        'code': error.code,
        'message': error.message,
    }
    if error.details:
        error_body['details'] = error.details
    if error.fields:
        error_body['fields'] = error.fields

    payload = {
        'success': False,
        'error': error_body,
        'request_id': request_id,
        'timestamp': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    }
    return jsonify(payload), error.http_status


def register_error_handlers(app: Flask, logger):
    @app.before_request
    def attach_request_id():
        g.request_id = f'req_{uuid.uuid4().hex[:8]}'

    @app.errorhandler(AppError)
    def handle_app_error(err: AppError):
        return build_error_response(err)

    @app.errorhandler(HTTPException)
    def handle_http_exception(err: HTTPException):
        code_map = {
            400: 'BAD_REQUEST',
            404: 'NOT_FOUND',
            405: 'METHOD_NOT_ALLOWED',
            415: 'UNSUPPORTED_MEDIA_TYPE',
        }
        return build_error_response(
            AppError(
                code=code_map.get(err.code, 'HTTP_ERROR'),
                message=err.description or 'Invalid request.',
                http_status=err.code or 400,
            )
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(err: Exception):
        logger.error(
            'Unhandled backend error request_id=%s type=%s',
            getattr(g, 'request_id', 'unknown'),
            type(err).__name__,
        )
        return build_error_response(DatabaseOperationError())
