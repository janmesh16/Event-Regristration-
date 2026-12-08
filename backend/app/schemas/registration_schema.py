from typing import Any
from app.utils.errors import ValidationError
from app.utils.validators import (
    has_disallowed_control_chars,
    is_valid_email,
    is_valid_phone,
    normalize_email,
)

ALLOWED_TICKET_TYPES = {'GENERAL', 'STUDENT', 'SPEAKER'}

CANONICAL_FIELDS = {
    'event_id',
    'full_name',
    'email',
    'organization',
    'phone',
    'ticket_type',
    'accommodation_notes',
}

FIELD_ALIASES = {
    'college': 'organization',
    'contact_number': 'phone',
    'special_requirements': 'accommodation_notes',
}

ALLOWED_INPUT_FIELDS = CANONICAL_FIELDS | set(FIELD_ALIASES.keys())


def _add_error(details: list[dict], fields: dict[str, str], field: str, issue: str) -> None:
    details.append({'field': field, 'issue': issue})
    if field not in fields:
        fields[field] = issue


def validate_registration_payload(raw_data: Any) -> dict[str, Any]:
    """
    Validate and normalize an incoming POST /api/registrations payload.
    Enforces strict allowlisting (mass-assignment protection), mandatory fields,
    types, lengths, email format, and optional field constraints.
    """
    if not isinstance(raw_data, dict):
        raise ValidationError(
            message='Request body must be a valid JSON object.',
            code='INVALID_JSON',
        )

    unknown_fields = sorted(set(raw_data.keys()) - ALLOWED_INPUT_FIELDS)
    if unknown_fields:
        details = [
            {'field': field, 'issue': 'Unrecognized or restricted field is not allowed.'}
            for field in unknown_fields
        ]
        fields = {field: 'Unrecognized or restricted field is not allowed.' for field in unknown_fields}
        raise ValidationError(
            message='Request contains unsupported or restricted fields.',
            details=details,
            fields=fields,
        )

    # Resolve optional backward-compatible aliases into canonical keys
    normalized_input = dict(raw_data)
    for alias, canonical in FIELD_ALIASES.items():
        if alias in normalized_input and canonical not in normalized_input:
            normalized_input[canonical] = normalized_input[alias]

    details: list[dict] = []
    fields: dict[str, str] = {}

    # 1. event_id (mandatory positive integer)
    raw_event_id = normalized_input.get('event_id')
    if raw_event_id is None:
        _add_error(details, fields, 'event_id', 'Event identifier is required.')
        event_id = None
    elif not isinstance(raw_event_id, int) or isinstance(raw_event_id, bool) or raw_event_id <= 0:
        _add_error(details, fields, 'event_id', 'Event identifier must be a positive integer.')
        event_id = None
    else:
        event_id = raw_event_id

    # 2. full_name (mandatory, 2-150 non-whitespace chars)
    raw_full_name = normalized_input.get('full_name')
    full_name = ''
    if raw_full_name is None:
        _add_error(details, fields, 'full_name', 'Full name is required.')
    elif not isinstance(raw_full_name, str):
        _add_error(details, fields, 'full_name', 'Full name must be a text string.')
    else:
        full_name = raw_full_name.strip()
        if not full_name:
            _add_error(details, fields, 'full_name', 'Full name cannot be blank or whitespace only.')
        elif has_disallowed_control_chars(full_name):
            _add_error(details, fields, 'full_name', 'Full name contains invalid characters.')
        elif len(full_name) < 2:
            _add_error(details, fields, 'full_name', 'Full name must be at least 2 characters.')
        elif len(full_name) > 150:
            _add_error(details, fields, 'full_name', 'Full name must be 150 characters or fewer.')

    # 3. email (mandatory, valid email format, normalized)
    raw_email = normalized_input.get('email')
    email_trimmed = ''
    normalized_email_val = ''
    if raw_email is None:
        _add_error(details, fields, 'email', 'Email address is required.')
    elif not isinstance(raw_email, str):
        _add_error(details, fields, 'email', 'Email address must be a text string.')
    else:
        email_trimmed = raw_email.strip()
        if not email_trimmed:
            _add_error(details, fields, 'email', 'Email address cannot be blank or whitespace only.')
        elif not is_valid_email(email_trimmed):
            _add_error(details, fields, 'email', 'Enter a valid email address (e.g., you@example.com).')
        else:
            normalized_email_val = normalize_email(email_trimmed)

    # 4. organization (optional, <= 150 chars)
    raw_org = normalized_input.get('organization')
    organization: str | None = None
    if raw_org is not None:
        if not isinstance(raw_org, str):
            _add_error(details, fields, 'organization', 'Organization must be a text string.')
        else:
            cleaned_org = raw_org.strip()
            if cleaned_org:
                if has_disallowed_control_chars(cleaned_org):
                    _add_error(details, fields, 'organization', 'Organization contains invalid characters.')
                elif len(cleaned_org) > 150:
                    _add_error(details, fields, 'organization', 'Organization must be 150 characters or fewer.')
                else:
                    organization = cleaned_org

    # 5. phone (optional, <= 30 chars, valid phone format when non-empty)
    raw_phone = normalized_input.get('phone')
    phone: str | None = None
    if raw_phone is not None:
        if not isinstance(raw_phone, str):
            _add_error(details, fields, 'phone', 'Contact number must be a text string.')
        else:
            cleaned_phone = raw_phone.strip()
            if cleaned_phone:
                if not is_valid_phone(cleaned_phone):
                    _add_error(
                        details,
                        fields,
                        'phone',
                        'Contact number must be 7–30 valid digits, spaces, +, or hyphens.',
                    )
                else:
                    phone = cleaned_phone

    # 6. ticket_type (optional, defaults to GENERAL)
    raw_ticket = normalized_input.get('ticket_type')
    ticket_type = 'GENERAL'
    if raw_ticket is not None:
        if not isinstance(raw_ticket, str):
            _add_error(details, fields, 'ticket_type', 'Ticket type must be a text string.')
        else:
            cleaned_ticket = raw_ticket.strip().upper()
            if cleaned_ticket:
                if cleaned_ticket not in ALLOWED_TICKET_TYPES:
                    _add_error(
                        details,
                        fields,
                        'ticket_type',
                        'Ticket type must be GENERAL, STUDENT, or SPEAKER.',
                    )
                else:
                    ticket_type = cleaned_ticket

    # 7. accommodation_notes (optional, <= 1000 chars, stored verbatim after trim)
    raw_notes = normalized_input.get('accommodation_notes')
    accommodation_notes: str | None = None
    if raw_notes is not None:
        if not isinstance(raw_notes, str):
            _add_error(
                details,
                fields,
                'accommodation_notes',
                'Special requirements must be a text string.',
            )
        else:
            cleaned_notes = raw_notes.strip()
            if cleaned_notes:
                if has_disallowed_control_chars(cleaned_notes, allow_newlines=True):
                    _add_error(
                        details,
                        fields,
                        'accommodation_notes',
                        'Special requirements contain invalid control characters.',
                    )
                elif len(cleaned_notes) > 1000:
                    _add_error(
                        details,
                        fields,
                        'accommodation_notes',
                        'Special requirements must be 1000 characters or fewer.',
                    )
                else:
                    accommodation_notes = cleaned_notes

    if details:
        raise ValidationError(
            message='Please correct the submitted information.',
            details=details,
            fields=fields,
        )

    return {
        'event_id': event_id,
        'full_name': full_name,
        'email': email_trimmed,
        'normalized_email': normalized_email_val,
        'organization': organization,
        'phone': phone,
        'ticket_type': ticket_type,
        'notes_submitted': accommodation_notes,
    }
