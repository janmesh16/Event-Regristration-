import logging


def get_logger(name: str = 'event_registration') -> logging.Logger:
    """
    Configure PII-safe logger.
    Callers must never log attendee emails, names, phone numbers, or accommodation notes.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            '%(asctime)s %(levelname)s [%(name)s] %(message)s'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger
