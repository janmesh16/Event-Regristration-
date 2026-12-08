const ERROR_CONFIG = {
  VALIDATION_ERROR: {
    title: 'Please check your registration details',
    tone: 'danger',
  },
  DUPLICATE_REGISTRATION: {
    title: 'Already registered for this event',
    tone: 'warning',
  },
  CAPACITY_FULL: {
    title: 'Event capacity reached',
    tone: 'warning',
  },
  EVENT_UNAVAILABLE: {
    title: 'Event unavailable for registration',
    tone: 'warning',
  },
  NETWORK_ERROR: {
    title: 'Unable to reach the registration server',
    tone: 'danger',
  },
};

export function ErrorMessage({
  status,
  message,
  isDemo = false,
  onRetry,
  onEditForm,
}) {
  if (!message || status === 'IDLE' || status === 'SUBMITTING' || status === 'SUCCESS') {
    return null;
  }

  const config = ERROR_CONFIG[status] || ERROR_CONFIG.NETWORK_ERROR;

  return (
    <div
      className={`alert-banner alert-banner--${config.tone}`}
      role="alert"
      aria-live="assertive"
    >
      <div className="alert-icon" aria-hidden="true">
        !
      </div>
      <div className="alert-content">
        <p className="alert-title">
          {config.title}
          {isDemo ? ' (DEMO MODE)' : ''}
        </p>
        <p className="alert-message">{message}</p>

        {(status === 'NETWORK_ERROR' || status === 'DUPLICATE_REGISTRATION') && (
          <div className="alert-actions">
            {status === 'NETWORK_ERROR' && onRetry && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
                Try Again
              </button>
            )}
            {status === 'DUPLICATE_REGISTRATION' && onEditForm && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={onEditForm}>
                Change Email Address
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
