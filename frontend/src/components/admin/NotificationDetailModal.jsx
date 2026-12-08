import { useEffect, useRef } from 'react';

function formatDate(iso) {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(dt);
}

export function NotificationDetailModal({
  open,
  detail,
  canRetry,
  loading,
  error,
  actionError,
  retrying,
  onClose,
  onRetry,
}) {
  const dialogRef = useRef(null);
  const item = detail?.notification || null;
  const attempts = detail?.attempts || [];

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      if (typeof dialog.showModal === 'function') {
        dialog.showModal();
      } else {
        dialog.setAttribute('open', '');
      }
    } else if (!open && dialog.open) {
      if (typeof dialog.close === 'function') {
        dialog.close();
      } else {
        dialog.removeAttribute('open');
      }
    }
  }, [open]);

  if (!open) {
    return null;
  }

  const eligibleForRetry =
    canRetry &&
    item &&
    item.delivery_status !== 'sent' &&
    item.delivery_status !== 'cancelled' &&
    item.retry_count < item.max_retries;

  return (
    <dialog
      ref={dialogRef}
      className="attendee-dialog request-detail-dialog"
      aria-labelledby="notification-detail-heading"
      onClose={onClose}
    >
      <div className="dialog-surface">
        <div className="dialog-header">
          <div>
            <p className="dialog-eyebrow">Notification Delivery Record</p>
            <h2 id="notification-detail-heading" className="dialog-title">
              {item?.notification_reference || 'Notification Details'}
            </h2>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={onClose}
            aria-label="Close notification detail"
          >
            Close
          </button>
        </div>

        <div className="dialog-body">
          {loading ? (
            <div className="admin-state-box" role="status">
              <p>Loading notification metadata and delivery attempts...</p>
            </div>
          ) : error ? (
            <div className="alert-banner alert-banner--danger" role="alert">
              <p className="alert-message">{error}</p>
            </div>
          ) : !item ? (
            <p className="admin-empty-sub">Notification details unavailable.</p>
          ) : (
            <>
              {actionError && (
                <div className="alert-banner alert-banner--danger" role="alert">
                  <p className="alert-message">{actionError}</p>
                </div>
              )}

              <section className="detail-section">
                <h3 className="detail-section-title">Delivery Summary</h3>
                <dl className="detail-grid">
                  <div>
                    <dt>Type</dt>
                    <dd>{item.notification_type}</dd>
                  </div>
                  <div>
                    <dt>Status</dt>
                    <dd>
                      <span className={`status-badge status-badge--${item.delivery_status}`}>
                        {item.delivery_status}
                      </span>
                    </dd>
                  </div>
                  <div>
                    <dt>Recipient (Masked)</dt>
                    <dd>{item.recipient_masked}</dd>
                  </div>
                  <div>
                    <dt>Event</dt>
                    <dd>{item.event_title || `Event #${item.event_id}`}</dd>
                  </div>
                  <div>
                    <dt>Linked Reference</dt>
                    <dd>{item.related_reference || '—'}</dd>
                  </div>
                  <div>
                    <dt>Provider</dt>
                    <dd>{item.provider_name || 'unassigned'}</dd>
                  </div>
                  <div>
                    <dt>Subject</dt>
                    <dd>{item.subject}</dd>
                  </div>
                  <div>
                    <dt>Retries</dt>
                    <dd>
                      {item.retry_count} / {item.max_retries}
                    </dd>
                  </div>
                  <div>
                    <dt>Sent At</dt>
                    <dd>{formatDate(item.sent_at)}</dd>
                  </div>
                  <div>
                    <dt>Provider Message ID</dt>
                    <dd className="mono-small">{item.provider_message_id || '—'}</dd>
                  </div>
                </dl>

                {(item.last_error_code || item.error_message) && (
                  <div className="detail-quote-box detail-quote-box--error">
                    <p className="detail-quote-label">Sanitized Diagnostic</p>
                    <p className="detail-quote-text">
                      <strong>{item.last_error_code || 'ERROR'}:</strong>{' '}
                      {item.error_message || 'Delivery failed.'}
                    </p>
                  </div>
                )}

                {eligibleForRetry && (
                  <div className="retry-action-row">
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={retrying}
                      onClick={() => onRetry(item.id)}
                    >
                      {retrying ? 'Retrying...' : 'Retry Delivery Now'}
                    </button>
                  </div>
                )}
              </section>

              <section className="detail-section">
                <h3 className="detail-section-title">Delivery Attempts</h3>
                {attempts.length === 0 ? (
                  <p className="admin-empty-sub">No delivery attempts recorded yet.</p>
                ) : (
                  <ul className="audit-history-list">
                    {attempts.map((att) => (
                      <li key={att.id} className="audit-history-item">
                        <span className="audit-action-badge">Attempt #{att.attempt_number}</span>
                        <span>
                          <strong>{att.attempt_status}</strong> via {att.provider_name}
                        </span>
                        {att.error_code && (
                          <span className="table-subtext">
                            ({att.error_code}: {att.error_message})
                          </span>
                        )}
                        <span className="audit-meta">{formatDate(att.attempted_at)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </>
          )}
        </div>
      </div>
    </dialog>
  );
}
