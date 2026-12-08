from typing import Any
from app.schemas.admin_schema import (
    DEFAULT_PAGE_LIMIT,
    MAX_PAGE_LIMIT,
    _parse_date,
    _parse_positive_int,
)
from app.utils.errors import ValidationError

ALLOWED_NOTIFICATION_TYPES = {
    'REGISTRATION_ACK',
    'SPECIAL_REQUEST_RECEIVED',
    'SPECIAL_REQUEST_UPDATED',
    'ESCALATION_ALERT',
    'STAFF_REQUEST_ALERT',
    'REQUEST_ASSIGNED',
    'REQUEST_STATUS_UPDATE',
    'ESCALATION_CREATED',
}

ALLOWED_DELIVERY_STATUSES = {
    'pending',
    'processing',
    'sent',
    'failed',
    'retry_scheduled',
    'cancelled',
}


def validate_notifications_list_params(args) -> dict[str, Any]:
    page = _parse_positive_int(args.get('page'), 'page', default=1)
    raw_limit = args.get('limit') if args.get('limit') is not None else args.get('page_size')
    page_size = _parse_positive_int(
        raw_limit, 'limit', default=DEFAULT_PAGE_LIMIT, max_val=MAX_PAGE_LIMIT
    )
    event_id = _parse_positive_int(args.get('event_id'), 'event_id', default=None)

    raw_type = args.get('notification_type')
    notification_type = None
    if raw_type is not None and raw_type.strip() != '':
        upper = raw_type.strip().upper()
        if upper not in ALLOWED_NOTIFICATION_TYPES:
            raise ValidationError(
                message='Invalid notification_type filter.',
                details=[{'field': 'notification_type', 'issue': 'Unsupported notification type.'}],
                fields={'notification_type': 'Unsupported notification type.'},
            )
        notification_type = upper

    raw_status = args.get('delivery_status')
    delivery_status = None
    if raw_status is not None and raw_status.strip() != '':
        lower = raw_status.strip().lower()
        if lower not in ALLOWED_DELIVERY_STATUSES:
            raise ValidationError(
                message='Invalid delivery_status filter.',
                details=[{'field': 'delivery_status', 'issue': 'Unsupported delivery status.'}],
                fields={'delivery_status': 'Unsupported delivery status.'},
            )
        delivery_status = lower

    date_from = _parse_date(args.get('date_from'), 'date_from')
    date_to = _parse_date(args.get('date_to'), 'date_to')
    if date_from and date_to and date_from > date_to:
        raise ValidationError(
            message='date_from cannot be later than date_to.',
            details=[{'field': 'date_from', 'issue': 'Start date must be on or before end date.'}],
            fields={'date_from': 'Start date must be on or before end date.'},
        )

    raw_search = args.get('search')
    search = None
    if raw_search is not None and raw_search.strip() != '':
        cleaned = raw_search.strip()
        if len(cleaned) > 150:
            raise ValidationError(
                message='Search query is too long.',
                details=[{'field': 'search', 'issue': 'Search must be 150 characters or fewer.'}],
                fields={'search': 'Search must be 150 characters or fewer.'},
            )
        search = cleaned

    return {
        'page': page,
        'limit': page_size,
        'page_size': page_size,
        'event_id': event_id,
        'notification_type': notification_type,
        'delivery_status': delivery_status,
        'date_from': date_from,
        'date_to': date_to,
        'search': search,
    }
