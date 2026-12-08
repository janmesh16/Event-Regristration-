from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
import smtplib
import socket
from app.utils.logging_utils import get_logger
from app.utils.validators import is_valid_email, normalize_email

logger = get_logger(__name__)

TRANSIENT_SMTP_CODES = {421, 450, 451, 452, 454}


@dataclass(frozen=True)
class EmailDeliveryResult:
    provider_name: str
    provider_message_id: str


class EmailDeliveryError(Exception):
    """Structured, credential-safe provider error supporting retry classification."""

    def __init__(
        self,
        *,
        error_code: str,
        safe_message: str,
        is_transient: bool,
        provider_name: str = 'smtp',
    ):
        super().__init__(safe_message)
        self.error_code = error_code[:64]
        self.safe_message = safe_message[:450]
        self.is_transient = is_transient
        self.provider_name = provider_name[:40]


def sanitize_header_text(value: str, *, field_name: str = 'header', max_len: int = 200) -> str:
    """Prevent CRLF/header-injection attacks in email headers."""
    if not isinstance(value, str):
        raise EmailDeliveryError(
            error_code='INVALID_HEADER',
            safe_message=f'Invalid {field_name} format.',
            is_transient=False,
        )
    if '\r' in value or '\n' in value or '\x00' in value:
        raise EmailDeliveryError(
            error_code='HEADER_INJECTION_BLOCKED',
            safe_message=f'Rejected unsafe control characters in {field_name}.',
            is_transient=False,
        )
    cleaned = ' '.join(value.strip().split())
    if not cleaned:
        raise EmailDeliveryError(
            error_code='EMPTY_HEADER',
            safe_message=f'{field_name} cannot be empty.',
            is_transient=False,
        )
    return cleaned[:max_len]


def validate_recipient_email(raw_email: str) -> str:
    """Validate and normalize recipient email while blocking header injection."""
    safe = sanitize_header_text(raw_email, field_name='recipient_email', max_len=254)
    normalized = normalize_email(safe)
    if not is_valid_email(normalized):
        raise EmailDeliveryError(
            error_code='INVALID_RECIPIENT_EMAIL',
            safe_message='Recipient email address failed validation.',
            is_transient=False,
        )
    return normalized


class SmtpEmailProvider:
    """Configurable SMTP transactional email adapter (supports Mailpit & production TLS SMTP)."""

    provider_name = 'smtp'

    def __init__(self, mail_params: dict):
        self.host = (mail_params.get('host') or '').strip()
        self.port = int(mail_params.get('port') or 587)
        self.username = (mail_params.get('username') or '').strip()
        self.password = mail_params.get('password') or ''
        self.from_address = (mail_params.get('from_address') or '').strip()
        self.from_name = (mail_params.get('from_name') or 'EventFlow Organizing Team').strip()
        self.use_tls = bool(mail_params.get('use_tls', True))
        self.use_ssl = bool(mail_params.get('use_ssl', False))
        self.timeout_seconds = float(mail_params.get('timeout_seconds') or 10.0)

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
    ) -> EmailDeliveryResult:
        if not self.host:
            raise EmailDeliveryError(
                error_code='MAIL_PROVIDER_NOT_CONFIGURED',
                safe_message='SMTP host is not configured.',
                is_transient=False,
                provider_name=self.provider_name,
            )

        clean_to = validate_recipient_email(to_email)
        clean_from = validate_recipient_email(self.from_address)
        clean_from_name = sanitize_header_text(self.from_name, field_name='from_name', max_len=120)
        clean_subject = sanitize_header_text(subject, field_name='subject', max_len=240)

        msg = EmailMessage()
        msg['From'] = formataddr((clean_from_name, clean_from))
        msg['To'] = clean_to
        msg['Subject'] = clean_subject
        message_id = make_msgid(domain=clean_from.split('@')[-1])
        msg['Message-ID'] = message_id
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype='html')

        client = None
        try:
            if self.use_ssl:
                client = smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout_seconds)
            else:
                client = smtplib.SMTP(self.host, self.port, timeout=self.timeout_seconds)
                client.ehlo()
                if self.use_tls:
                    client.starttls()
                    client.ehlo()

            if self.username and self.password:
                client.login(self.username, self.password)

            refused = client.send_message(msg)
            if refused:
                raise EmailDeliveryError(
                    error_code='SMTP_RECIPIENT_REFUSED',
                    safe_message='SMTP server refused one or more recipient addresses.',
                    is_transient=False,
                    provider_name=self.provider_name,
                )
            return EmailDeliveryResult(
                provider_name=self.provider_name,
                provider_message_id=message_id,
            )
        except EmailDeliveryError:
            raise
        except smtplib.SMTPAuthenticationError as exc:
            raise EmailDeliveryError(
                error_code='SMTP_AUTH_FAILED',
                safe_message='SMTP authentication failed. Verify configured mail credentials.',
                is_transient=False,
                provider_name=self.provider_name,
            ) from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise EmailDeliveryError(
                error_code='SMTP_RECIPIENT_REFUSED',
                safe_message='Recipient email address was rejected by the mail server.',
                is_transient=False,
                provider_name=self.provider_name,
            ) from exc
        except smtplib.SMTPResponseException as exc:
            code = int(getattr(exc, 'smtp_code', 500) or 500)
            is_transient = code in TRANSIENT_SMTP_CODES or (400 <= code < 500)
            raise EmailDeliveryError(
                error_code=f'SMTP_ERROR_{code}',
                safe_message=f'SMTP server responded with status code {code}.',
                is_transient=is_transient,
                provider_name=self.provider_name,
            ) from exc
        except (
            socket.timeout,
            TimeoutError,
            smtplib.SMTPServerDisconnected,
            smtplib.SMTPConnectError,
            OSError,
        ) as exc:
            raise EmailDeliveryError(
                error_code='SMTP_CONNECTION_ERROR',
                safe_message=f'Temporary network/SMTP connection error ({type(exc).__name__}).',
                is_transient=True,
                provider_name=self.provider_name,
            ) from exc
        except smtplib.SMTPException as exc:
            raise EmailDeliveryError(
                error_code='SMTP_PROTOCOL_ERROR',
                safe_message=f'SMTP delivery error ({type(exc).__name__}).',
                is_transient=False,
                provider_name=self.provider_name,
            ) from exc
        finally:
            if client is not None:
                try:
                    client.quit()
                except Exception:
                    pass


class TestAdapterEmailProvider:
    """Non-external test/sandbox adapter for local verification without real email transmission."""

    __test__ = False
    provider_name = 'test_adapter'
    sent_messages: list[dict] = []

    def __init__(self, mail_params: dict | None = None):
        self.from_address = ((mail_params or {}).get('from_address') or 'noreply@eventflow.local').strip()

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        text_body: str,
        html_body: str,
    ) -> EmailDeliveryResult:
        clean_to = validate_recipient_email(to_email)
        clean_subject = sanitize_header_text(subject, field_name='subject', max_len=240)
        message_id = make_msgid(domain='test-adapter.local')
        self.sent_messages.append(
            {
                'to_email': clean_to,
                'subject': clean_subject,
                'text_body': text_body,
                'html_body': html_body,
                'provider_message_id': message_id,
            }
        )
        return EmailDeliveryResult(
            provider_name=self.provider_name,
            provider_message_id=message_id,
        )


def get_email_provider(mail_params: dict):
    """Instantiate configured email delivery provider without leaking credentials."""
    provider = (mail_params.get('provider') or 'disabled').strip().lower()
    if provider == 'smtp':
        return SmtpEmailProvider(mail_params)
    if provider == 'test_adapter':
        return TestAdapterEmailProvider(mail_params)
    return None


def send_email_via_provider(
    mail_params: dict,
    *,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> EmailDeliveryResult:
    """Validate headers/addresses and deliver through configured provider."""
    provider = get_email_provider(mail_params)
    if provider is None:
        raise EmailDeliveryError(
            error_code='MAIL_PROVIDER_NOT_CONFIGURED',
            safe_message='Email provider is not configured (MAIL_PROVIDER=disabled).',
            is_transient=False,
            provider_name=(mail_params.get('provider') or 'disabled'),
        )
    return provider.send(
        to_email=to_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
    )
