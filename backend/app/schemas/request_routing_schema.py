from typing import Any
from app.schemas.admin_schema import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT, _parse_positive_int
from app.utils.errors import ValidationError

ALLOWED_SPECIAL_REQUEST_STATUSES = {
    'PENDING',
    'IN_REVIEW',
    'PENDING_REVIEW',
    'UNASSIGNED',
    'ASSIGNED',
    'IN_PROGRESS',
    'AWAITING_ATTENDEE',
    'RESOLVED',
    'CLOSED',
    'APPROVED',
    'REJECTED',
    'FULFILLED',
}

ALLOWED_ESCALATION_STATUSES = {
    'OPEN',
    'UNANSWERED',
    'PENDING_ASSIGNMENT',
    'ASSIGNED',
    'IN_PROGRESS',
    'AWAITING_CLARIFICATION',
    'ANSWERED',
    'RESOLVED',
    'CLOSED',
    'DISMISSED',
}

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

ALLOWED_PRIORITIES = {'LOW', 'MEDIUM', 'HIGH', 'URGENT'}


def _parse_assigned_filter(raw: str | None, field: str) -> str | int | None:
    if raw is None or raw.strip() == '':
        return None
    cleaned = raw.strip().lower()
    if cleaned == 'unassigned':
        return 'unassigned'
    if cleaned.isdigit() and int(cleaned) > 0:
        return int(cleaned)
    raise ValidationError(
        message=f'Invalid {field} filter parameter.',
        details=[{'field': field, 'issue': f'{field} must be a positive integer or "unassigned".'}],
        fields={field: f'{field} must be a positive integer or "unassigned".'},
    )


def validate_special_requests_list_params(args) -> dict[str, Any]:
    page = _parse_positive_int(args.get('page'), 'page', default=1)
    raw_limit = args.get('limit') if args.get('limit') is not None else args.get('page_size')
    page_size = _parse_positive_int(raw_limit, 'limit', default=DEFAULT_PAGE_LIMIT, max_val=MAX_PAGE_LIMIT)
    event_id = _parse_positive_int(args.get('event_id'), 'event_id', default=None)

    raw_status = args.get('status')
    status = None
    if raw_status is not None and raw_status.strip() != '':
        upper = raw_status.strip().upper()
        if upper not in ALLOWED_SPECIAL_REQUEST_STATUSES:
            raise ValidationError(
                message='Invalid special request status filter.',
                details=[{'field': 'status', 'issue': 'Unsupported special request status.'}],
                fields={'status': 'Unsupported special request status.'},
            )
        status = upper

    raw_type = args.get('request_type')
    request_type = None
    if raw_type is not None and raw_type.strip() != '':
        upper = raw_type.strip().upper()
        if upper not in ALLOWED_REQUEST_TYPES:
            raise ValidationError(
                message='Invalid special request type filter.',
                details=[{'field': 'request_type', 'issue': 'Unsupported special request type.'}],
                fields={'request_type': 'Unsupported special request type.'},
            )
        request_type = upper

    raw_priority = args.get('priority')
    priority = None
    if raw_priority is not None and raw_priority.strip() != '':
        upper = raw_priority.strip().upper()
        if upper not in ALLOWED_PRIORITIES:
            raise ValidationError(
                message='Invalid priority filter.',
                details=[{'field': 'priority', 'issue': 'Priority must be LOW, MEDIUM, HIGH, or URGENT.'}],
                fields={'priority': 'Priority must be LOW, MEDIUM, HIGH, or URGENT.'},
            )
        priority = upper

    assigned_staff_id = _parse_assigned_filter(args.get('assigned_staff_id'), 'assigned_staff_id')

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
        'status': status,
        'request_type': request_type,
        'priority': priority,
        'assigned_staff_id': assigned_staff_id,
        'search': search,
    }


def validate_escalations_list_params(args) -> dict[str, Any]:
    page = _parse_positive_int(args.get('page'), 'page', default=1)
    raw_limit = args.get('limit') if args.get('limit') is not None else args.get('page_size')
    page_size = _parse_positive_int(raw_limit, 'limit', default=DEFAULT_PAGE_LIMIT, max_val=MAX_PAGE_LIMIT)
    event_id = _parse_positive_int(args.get('event_id'), 'event_id', default=None)

    raw_status = args.get('status')
    status = None
    if raw_status is not None and raw_status.strip() != '':
        upper = raw_status.strip().upper()
        if upper not in ALLOWED_ESCALATION_STATUSES:
            raise ValidationError(
                message='Invalid escalation status filter.',
                details=[{'field': 'status', 'issue': 'Unsupported escalation status.'}],
                fields={'status': 'Unsupported escalation status.'},
            )
        status = upper

    raw_cat = args.get('question_category')
    question_category = None
    if raw_cat is not None and raw_cat.strip() != '':
        question_category = raw_cat.strip()[:80]

    assigned_to = _parse_assigned_filter(args.get('assigned_to'), 'assigned_to')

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
        'status': status,
        'question_category': question_category,
        'assigned_to': assigned_to,
        'search': search,
    }


def validate_assignment_payload(raw_data: Any) -> dict[str, Any]:
    if not isinstance(raw_data, dict):
        raise ValidationError(message='Request body must be a valid JSON object.', code='INVALID_JSON')

    staff_id = raw_data.get('assigned_staff_id')
    if staff_id is None and 'assigned_to' in raw_data:
        staff_id = raw_data.get('assigned_to')

    if isinstance(staff_id, bool) or not isinstance(staff_id, int) or staff_id <= 0:
        raise ValidationError(
            message='A valid positive staff user ID is required.',
            details=[{'field': 'assigned_staff_id', 'issue': 'Must be a positive integer.'}],
            fields={'assigned_staff_id': 'Must be a positive integer.'},
        )

    return {'staff_id': staff_id}


def validate_status_update_payload(raw_data: Any, *, allowed_statuses: set[str]) -> dict[str, Any]:
    if not isinstance(raw_data, dict):
        raise ValidationError(message='Request body must be a valid JSON object.', code='INVALID_JSON')

    raw_status = raw_data.get('status')
    if not isinstance(raw_status, str) or not raw_status.strip():
        raise ValidationError(
            message='Status is required.',
            details=[{'field': 'status', 'issue': 'status must be a non-empty string.'}],
            fields={'status': 'status must be a non-empty string.'},
        )

    status = raw_status.strip().upper()
    if status not in allowed_statuses:
        raise ValidationError(
            message='Unsupported status value.',
            details=[{'field': 'status', 'issue': f'Status "{status}" is not recognized.'}],
            fields={'status': f'Status "{status}" is not recognized.'},
        )

    notes = raw_data.get('notes')
    if notes is None:
        notes = raw_data.get('coordinator_notes') if 'coordinator_notes' in raw_data else raw_data.get('resolution_notes')

    cleaned_notes = None
    if notes is not None:
        if not isinstance(notes, str):
            raise ValidationError(
                message='Notes must be a string.',
                details=[{'field': 'notes', 'issue': 'Notes must be text.'}],
                fields={'notes': 'Notes must be text.'},
            )
        stripped = notes.strip()
        if len(stripped) > 2000:
            raise ValidationError(
                message='Notes are too long.',
                details=[{'field': 'notes', 'issue': 'Notes must be 2000 characters or fewer.'}],
                fields={'notes': 'Notes must be 2000 characters or fewer.'},
            )
        cleaned_notes = stripped or None

    return {'status': status, 'notes': cleaned_notes}


def validate_internal_note_payload(raw_data: Any) -> dict[str, str]:
    if not isinstance(raw_data, dict):
        raise ValidationError(message='Request body must be a valid JSON object.', code='INVALID_JSON')

    raw_note = raw_data.get('note_text')
    if raw_note is None and 'note' in raw_data:
        raw_note = raw_data.get('note')

    if not isinstance(raw_note, str) or not raw_note.strip():
        raise ValidationError(
            message='Internal note text is required.',
            details=[{'field': 'note_text', 'issue': 'Note text cannot be empty.'}],
            fields={'note_text': 'Note text cannot be empty.'},
        )

    cleaned = raw_note.strip()
    if len(cleaned) > 2000:
        raise ValidationError(
            message='Internal note is too long.',
            details=[{'field': 'note_text', 'issue': 'Note text must be 2000 characters or fewer.'}],
            fields={'note_text': 'Note text must be 2000 characters or fewer.'},
        )

    return {'note_text': cleaned}
