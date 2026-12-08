import { useEffect, useRef } from 'react';

function formatDetailDate(iso) {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(dt);
}

export function AttendeeDetails({ open, attendee, loading, error, onClose }) {
  const dialogRef = useRef(null);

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

  return (
    <dialog
      ref={dialogRef}
      className="attendee-dialog"
      aria-labelledby="attendee-detail-heading"
      onClose={onClose}
    >
      <div className="dialog-header">
        <div>
          <p className="step-eyebrow">Authorized Coordinator View</p>
          <h2 id="attendee-detail-heading" className="card-title">
            {attendee ? attendee.full_name : 'Attendee Details'}
          </h2>
        </div>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={onClose}
          aria-label="Close attendee details"
        >
          Close
        </button>
      </div>

      {loading && (
        <div className="admin-state-box" role="status">
          <p>Loading attendee record...</p>
        </div>
      )}

      {error && (
        <div className="alert-banner alert-banner--danger" role="alert">
          <div className="alert-icon" aria-hidden="true">
            !
          </div>
          <div className="alert-content">
            <p className="alert-title">Could not load details</p>
            <p className="alert-message">{error}</p>
          </div>
        </div>
      )}

      {!loading && !error && attendee && (
        <div className="dialog-body">
          <dl className="confirmation-details">
            <div className="confirmation-item">
              <dt>Registration ID</dt>
              <dd className="confirmation-code">{attendee.registration_code}</dd>
            </div>
            <div className="confirmation-item">
              <dt>Status</dt>
              <dd>{attendee.registration_status}</dd>
            </div>
            <div className="confirmation-item">
              <dt>Email Address</dt>
              <dd>{attendee.email}</dd>
            </div>
            <div className="confirmation-item">
              <dt>Contact Number</dt>
              <dd>{attendee.phone || 'Not provided'}</dd>
            </div>
            <div className="confirmation-item">
              <dt>College / Organization</dt>
              <dd>{attendee.organization || 'Not provided'}</dd>
            </div>
            <div className="confirmation-item">
              <dt>Ticket Category</dt>
              <dd>{attendee.ticket_type}</dd>
            </div>
            <div className="confirmation-item">
              <dt>Event</dt>
              <dd>{attendee.event_title}</dd>
            </div>
            <div className="confirmation-item">
              <dt>Registered At</dt>
              <dd>{formatDetailDate(attendee.registered_at)}</dd>
            </div>
          </dl>

          <section className="restricted-notes-box" aria-label="Restricted special requirements">
            <div className="restricted-notes-header">
              <h3>Special Requirements / Accommodation Details</h3>
              <span className="restricted-badge">Coordinator Restricted</span>
            </div>
            <p className="restricted-notes-text">
              {attendee.special_requirements || 'No special requirements submitted.'}
            </p>
          </section>
        </div>
      )}
    </dialog>
  );
}
