import re
from typing import Any
from app.utils.errors import ValidationError
from app.utils.validators import has_disallowed_control_chars

ALLOWED_ASSISTANT_FIELDS = {'event_id', 'message', 'session_id'}
ALLOWED_FAQ_CREATE_FIELDS = {
    'event_id',
    'category',
    'question',
    'answer',
    'keywords',
    'is_approved',
    'is_active',
    'display_order',
}
ALLOWED_FAQ_UPDATE_FIELDS = ALLOWED_FAQ_CREATE_FIELDS - {'event_id'}
SESSION_ID_REGEX = re.compile(r'^[A-Za-z0-9_\-]{8,64}$')


def validate_assistant_message_payload(raw_data: Any) -> dict[str, Any]:
    if not isinstance(raw_data, dict):
        raise ValidationError(
            message='Request body must be a valid JSON object.',
            code='INVALID_JSON',
        )

    unknown = sorted(set(raw_data.keys()) - ALLOWED_ASSISTANT_FIELDS)
    if unknown:
        raise ValidationError(
            message='Request contains unsupported fields.',
            details=[{'field': f, 'issue': 'Unsupported field.'} for f in unknown],
            fields={f: 'Unsupported field.' for f in unknown},
        )

    details: list[dict] = []
    fields: dict[str, str] = {}

    raw_event_id = raw_data.get('event_id')
    event_id = None
    if raw_event_id is None:
        details.append({'field': 'event_id', 'issue': 'Event identifier is required.'})
        fields['event_id'] = 'Event identifier is required.'
    elif not isinstance(raw_event_id, int) or isinstance(raw_event_id, bool) or raw_event_id <= 0:
        details.append({'field': 'event_id', 'issue': 'Event identifier must be a positive integer.'})
        fields['event_id'] = 'Event identifier must be a positive integer.'
    else:
        event_id = raw_event_id

    raw_message = raw_data.get('message')
    message = ''
    if raw_message is None:
        details.append({'field': 'message', 'issue': 'Question message is required.'})
        fields['message'] = 'Question message is required.'
    elif not isinstance(raw_message, str):
        details.append({'field': 'message', 'issue': 'Message must be a text string.'})
        fields['message'] = 'Message must be a text string.'
    else:
        cleaned = raw_message.strip()
        if not cleaned:
            details.append({'field': 'message', 'issue': 'Question message cannot be blank.'})
            fields['message'] = 'Question message cannot be blank.'
        elif has_disallowed_control_chars(cleaned, allow_newlines=True):
            details.append({'field': 'message', 'issue': 'Message contains invalid control characters.'})
            fields['message'] = 'Message contains invalid control characters.'
        elif len(cleaned) > 1000:
            details.append({'field': 'message', 'issue': 'Message must be 1000 characters or fewer.'})
            fields['message'] = 'Message must be 1000 characters or fewer.'
        else:
            message = cleaned

    raw_session_id = raw_data.get('session_id')
    session_id = None
    if raw_session_id is not None:
        if not isinstance(raw_session_id, str):
            details.append({'field': 'session_id', 'issue': 'session_id must be a string.'})
            fields['session_id'] = 'session_id must be a string.'
        else:
            cleaned_sid = raw_session_id.strip()
            if cleaned_sid:
                if not SESSION_ID_REGEX.match(cleaned_sid):
                    details.append(
                        {
                            'field': 'session_id',
                            'issue': 'session_id must be 8–64 alphanumeric, hyphen, or underscore characters.',
                        }
                    )
                    fields['session_id'] = 'Invalid session_id format.'
                else:
                    session_id = cleaned_sid

    if details:
        raise ValidationError(
            message='Please provide a valid event question.',
            details=details,
            fields=fields,
        )

    return {
        'event_id': event_id,
        'message': message,
        'session_id': session_id,
    }


def validate_faq_create_payload(raw_data: Any) -> dict[str, Any]:
    if not isinstance(raw_data, dict):
        raise ValidationError(message='Request body must be a JSON object.', code='INVALID_JSON')

    unknown = sorted(set(raw_data.keys()) - ALLOWED_FAQ_CREATE_FIELDS)
    if unknown:
        raise ValidationError(
            message='Unsupported fields in FAQ payload.',
            details=[{'field': f, 'issue': 'Unsupported field.'} for f in unknown],
            fields={f: 'Unsupported field.' for f in unknown},
        )

    details: list[dict] = []
    fields: dict[str, str] = {}

    raw_event_id = raw_data.get('event_id')
    if not isinstance(raw_event_id, int) or isinstance(raw_event_id, bool) or raw_event_id <= 0:
        details.append({'field': 'event_id', 'issue': 'Valid positive integer event_id is required.'})
        fields['event_id'] = 'Valid positive integer event_id is required.'

    category = _validate_text_field(raw_data.get('category'), 'category', 2, 80, True, details, fields)
    question = _validate_text_field(raw_data.get('question'), 'question', 5, 500, True, details, fields)
    answer = _validate_text_field(raw_data.get('answer'), 'answer', 5, 3000, True, details, fields, multiline=True)
    keywords = _validate_text_field(raw_data.get('keywords'), 'keywords', 0, 255, False, details, fields)

    is_approved = raw_data.get('is_approved', False)
    if not isinstance(is_approved, bool):
        details.append({'field': 'is_approved', 'issue': 'is_approved must be a boolean.'})
        fields['is_approved'] = 'is_approved must be a boolean.'

    is_active = raw_data.get('is_active', True)
    if not isinstance(is_active, bool):
        details.append({'field': 'is_active', 'issue': 'is_active must be a boolean.'})
        fields['is_active'] = 'is_active must be a boolean.'

    display_order = raw_data.get('display_order', 0)
    if not isinstance(display_order, int) or isinstance(display_order, bool) or display_order < 0:
        details.append({'field': 'display_order', 'issue': 'display_order must be a non-negative integer.'})
        fields['display_order'] = 'display_order must be a non-negative integer.'

    if details:
        raise ValidationError(message='Invalid FAQ details.', details=details, fields=fields)

    return {
        'event_id': raw_event_id,
        'category': category,
        'question': question,
        'answer': answer,
        'keywords': keywords or None,
        'is_approved': is_approved,
        'is_active': is_active,
        'display_order': display_order,
    }


def validate_faq_update_payload(raw_data: Any) -> dict[str, Any]:
    if not isinstance(raw_data, dict) or not raw_data:
        raise ValidationError(
            message='Request body must be a non-empty JSON object.',
            code='INVALID_JSON',
        )

    unknown = sorted(set(raw_data.keys()) - ALLOWED_FAQ_UPDATE_FIELDS)
    if unknown:
        raise ValidationError(
            message='Unsupported fields in FAQ update payload.',
            details=[{'field': f, 'issue': 'Unsupported field.'} for f in unknown],
            fields={f: 'Unsupported field.' for f in unknown},
        )

    details: list[dict] = []
    fields: dict[str, str] = {}
    updates: dict[str, Any] = {}

    if 'category' in raw_data:
        val = _validate_text_field(raw_data.get('category'), 'category', 2, 80, True, details, fields)
        if val is not None:
            updates['category'] = val

    if 'question' in raw_data:
        val = _validate_text_field(raw_data.get('question'), 'question', 5, 500, True, details, fields)
        if val is not None:
            updates['question'] = val

    if 'answer' in raw_data:
        val = _validate_text_field(raw_data.get('answer'), 'answer', 5, 3000, True, details, fields, multiline=True)
        if val is not None:
            updates['answer'] = val

    if 'keywords' in raw_data:
        val = _validate_text_field(raw_data.get('keywords'), 'keywords', 0, 255, False, details, fields)
        updates['keywords'] = val or None

    if 'is_approved' in raw_data:
        val = raw_data.get('is_approved')
        if not isinstance(val, bool):
            details.append({'field': 'is_approved', 'issue': 'is_approved must be a boolean.'})
            fields['is_approved'] = 'is_approved must be a boolean.'
        else:
            updates['is_approved'] = val

    if 'is_active' in raw_data:
        val = raw_data.get('is_active')
        if not isinstance(val, bool):
            details.append({'field': 'is_active', 'issue': 'is_active must be a boolean.'})
            fields['is_active'] = 'is_active must be a boolean.'
        else:
            updates['is_active'] = val

    if 'display_order' in raw_data:
        val = raw_data.get('display_order')
        if not isinstance(val, int) or isinstance(val, bool) or val < 0:
            details.append({'field': 'display_order', 'issue': 'display_order must be a non-negative integer.'})
            fields['display_order'] = 'display_order must be a non-negative integer.'
        else:
            updates['display_order'] = val

    if details:
        raise ValidationError(message='Invalid FAQ update details.', details=details, fields=fields)

    return updates


def _validate_text_field(
    raw_val: Any,
    name: str,
    min_len: int,
    max_len: int,
    required: bool,
    details: list[dict],
    fields: dict[str, str],
    *,
    multiline: bool = False,
) -> str | None:
    if raw_val is None:
        if required:
            details.append({'field': name, 'issue': f'{name} is required.'})
            fields[name] = f'{name} is required.'
        return None
    if not isinstance(raw_val, str):
        details.append({'field': name, 'issue': f'{name} must be a text string.'})
        fields[name] = f'{name} must be a text string.'
        return None
    cleaned = raw_val.strip()
    if required and not cleaned:
        details.append({'field': name, 'issue': f'{name} cannot be blank.'})
        fields[name] = f'{name} cannot be blank.'
        return None
    if cleaned and has_disallowed_control_chars(cleaned, allow_newlines=multiline):
        details.append({'field': name, 'issue': f'{name} contains invalid control characters.'})
        fields[name] = f'{name} contains invalid control characters.'
        return None
    if cleaned and len(cleaned) < min_len:
        details.append({'field': name, 'issue': f'{name} must be at least {min_len} characters.'})
        fields[name] = f'{name} must be at least {min_len} characters.'
        return None
    if len(cleaned) > max_len:
        details.append({'field': name, 'issue': f'{name} must be {max_len} characters or fewer.'})
        fields[name] = f'{name} must be {max_len} characters or fewer.'
        return None
    return cleaned
