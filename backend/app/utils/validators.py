import re
import secrets

EMAIL_REGEX = re.compile(r'^[^\s@<>()\[\]\\,;:\"]+@[^\s@<>()\[\]\\,;:\"]+\.[A-Za-z]{2,63}$')
PHONE_REGEX = re.compile(r'^[+\d][\d\s\-()]{5,28}\d$')
CONTROL_CHARS_INLINE_REGEX = re.compile(r'[\x00-\x1f\x7f]')
CONTROL_CHARS_MULTILINE_REGEX = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


def normalize_email(email: str) -> str:
    """Strip surrounding whitespace and lowercase email for canonical lookups/storage."""
    return email.strip().lower()


def is_valid_email(email: str) -> bool:
    """Validate email format and length after trimming."""
    cleaned = email.strip()
    if not cleaned or len(cleaned) > 255:
        return False
    if CONTROL_CHARS_INLINE_REGEX.search(cleaned):
        return False
    if '..' in cleaned:
        return False
    return bool(EMAIL_REGEX.match(cleaned))


def is_valid_phone(phone: str) -> bool:
    """Validate optional contact number format and length."""
    cleaned = phone.strip()
    if not cleaned or len(cleaned) > 30:
        return False
    return bool(PHONE_REGEX.match(cleaned))


def has_disallowed_control_chars(value: str, *, allow_newlines: bool = False) -> bool:
    pattern = CONTROL_CHARS_MULTILINE_REGEX if allow_newlines else CONTROL_CHARS_INLINE_REGEX
    return bool(pattern.search(value))


def generate_registration_code() -> str:
    """Generate a non-sequential public confirmation reference code (e.g., REG-7C4E19)."""
    return f'REG-{secrets.token_hex(3).upper()}'
