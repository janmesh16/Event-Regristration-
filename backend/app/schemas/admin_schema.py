from datetime import datetime
from typing import Any
from app.utils.errors import ValidationError
from app.utils.validators import is_valid_email, normalize_email

ALLOWED_LOGIN_FIELDS = {'email', 'password'}
ALLOWED_ATTENDEE_STATUSES = {'CONFIRMED', 'CANCELLED'}
ALLOWED_REQUEST_STATUSES = {'PENDING', 'IN_REVIEW', 'APPROVED', 'REJECTED', 'FULFILLED'}
ALLOWED_REQUEST_TYPES = {
    'ACCESSIBILITY',
    'MOBILITY',
    'VISUAL_HEARING',
    'DIETARY',
    'SEATING',
    'LANGUAGE',
    'MEDICAL',
    'OTHER',
}
MAX_PAGE_LIMIT = 100
DEFAULT_PAGE_LIMIT = 20


def validate_admin_login_payload(raw_data: Any) -> dict[str, str]:
    if not isinstance(raw_data, dict):
        raise ValidationError(
            message='Request body must be a valid JSON object.',
            code='INVALID_JSON',
        )

    unknown = sorted(set(raw_data.keys()) - ALLOWED_LOGIN_FIELDS)
    if unknown:
        raise ValidationError(
            message='Unexpected fields in login request.',
            details=[{'field': f, 'issue': 'Unsupported field.'} for f in unknown],
            fields={f: 'Unsupported field.' for f in unknown},
        )

    details: list[dict] = []
    fields: dict[str, str] = {}

    raw_email = raw_data.get('email')
    normalized_email = ''
    if not isinstance(raw_email, str) or not raw_email.strip():
        details.append({'field': 'email', 'issue': 'Administrator email is required.'})
        fields['email'] = 'Administrator email is required.'
    elif not is_valid_email(raw_email):
        details.append({'field': 'email', 'issue': 'Enter a valid email address.'})
        fields['email'] = 'Enter a valid email address.'
    else:
        normalized_email = normalize_email(raw_email)

    raw_password = raw_data.get('password')
    if not isinstance(raw_password, str) or not raw_password:
        details.append({'field': 'password', 'issue': 'Password is required.'})
        fields['password'] = 'Password is required.'
    elif len(raw_password) > 256:
        details.append({'field': 'password', 'issue': 'Password exceeds maximum length.'})
        fields['password'] = 'Password exceeds maximum length.'

    if details:
        raise ValidationError(
            message='Please enter a valid email and password.',
            details=details,
            fields=fields,
        )

    return {
        'email': normalized_email,
        'password': raw_password,
    }


def _parse_positive_int(raw: str | None, field: str, default: int | None = None, *, max_val: int | None = None) -> int | None:
    if raw is None or raw == '':
        return default
    if not raw.isdigit() or int(raw) <= 0:
        raise ValidationError(
            message=f'Invalid {field} query parameter.',
            details=[{'field': field, 'issue': f'{field} must be a positive integer.'}],
            fields={field: f'{field} must be a positive integer.'},
        )
    value = int(raw)
    if max_val is not None and value > max_val:
        return max_val
    return value


def _parse_date(raw: str | None, field: str) -> str | None:
    if raw is None or raw.strip() == '':
        return None
    cleaned = raw.strip()
    try:
        datetime.strptime(cleaned, '%Y-%m-%d')
    except ValueError as exc:
        raise ValidationError(
            message=f'Invalid {field} date format.',
            details=[{'field': field, 'issue': 'Date must follow YYYY-MM-DD format.'}],
            fields={field: 'Date must follow YYYY-MM-DD format.'},
        ) from exc
    return cleaned


def validate_attendee_list_params(args) -> dict[str, Any]:
    page = _parse_positive_int(args.get('page'), 'page', default=1)
    raw_limit = args.get('limit') if args.get('limit') is not None else args.get('page_size')
    limit = _parse_positive_int(raw_limit, 'limit', default=DEFAULT_PAGE_LIMIT, max_val=MAX_PAGE_LIMIT)
    event_id = _parse_positive_int(args.get('event_id'), 'event_id', default=None)

    raw_search = args.get('search')
    search = None
    if raw_search is not None:
        cleaned = raw_search.strip()
        if len(cleaned) > 150:
            raise ValidationError(
                message='Search query is too long.',
                details=[{'field': 'search', 'issue': 'Search must be 150 characters or fewer.'}],
                fields={'search': 'Search must be 150 characters or fewer.'},
            )
        if cleaned:
            search = cleaned

    raw_status = args.get('status')
    status = None
    if raw_status is not None and raw_status.strip() != '':
        upper = raw_status.strip().upper()
        if upper not in ALLOWED_ATTENDEE_STATUSES:
            raise ValidationError(
                message='Invalid registration status filter.',
                details=[{'field': 'status', 'issue': 'Status must be CONFIRMED or CANCELLED.'}],
                fields={'status': 'Status must be CONFIRMED or CANCELLED.'},
            )
        status = upper

    date_from = _parse_date(args.get('date_from'), 'date_from')
    date_to = _parse_date(args.get('date_to'), 'date_to')
    if date_from and date_to and date_from > date_to:
        raise ValidationError(
            message='date_from cannot be later than date_to.',
            details=[{'field': 'date_from', 'issue': 'Start date must be on or before end date.'}],
            fields={'date_from': 'Start date must be on or before end date.'},
        )

    return {
        'page': page,
        'limit': limit,
        'search': search,
        'event_id': event_id,
        'status': status,
        'date_from': date_from,
        'date_to': date_to,
    }


def validate_requests_list_params(args) -> dict[str, Any]:
    page = _parse_positive_int(args.get('page'), 'page', default=1)
    raw_limit = args.get('limit') if args.get('limit') is not None else args.get('page_size')
    limit = _parse_positive_int(raw_limit, 'limit', default=DEFAULT_PAGE_LIMIT, max_val=MAX_PAGE_LIMIT)
    event_id = _parse_positive_int(args.get('event_id'), 'event_id', default=None)

    raw_status = args.get('status')
    status = None
    if raw_status is not None and raw_status.strip() != '':
        upper = raw_status.strip().upper()
        if upper not in ALLOWED_REQUEST_STATUSES:
            raise ValidationError(
                message='Invalid special request status filter.',
                details=[{'field': 'status', 'issue': 'Unsupported request status.'}],
                fields={'status': 'Unsupported request status.'},
            )
        status = upper

    raw_type = args.get('request_type')
    request_type = None
    if raw_type is not None and raw_type.strip() != '':
        upper = raw_type.strip().upper()
        if upper not in ALLOWED_REQUEST_TYPES:
            raise ValidationError(
                message='Invalid special request type filter.',
                details=[{'field': 'request_type', 'issue': 'Unsupported request type.'}],
                fields={'request_type': 'Unsupported request type.'},
            )
        request_type = upper

    return {
        'page': page,
        'limit': limit,
        'event_id': event_id,
        'status': status,
        'request_type': request_type,
    }
