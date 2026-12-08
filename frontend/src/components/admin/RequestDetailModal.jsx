import { useEffect, useRef, useState } from 'react';

const SPECIAL_REQUEST_STATUS_OPTIONS = [
  'UNASSIGNED',
  'PENDING_REVIEW',
  'IN_REVIEW',
  'ASSIGNED',
  'IN_PROGRESS',
  'AWAITING_ATTENDEE',
  'RESOLVED',
  'APPROVED',
  'FULFILLED',
  'REJECTED',
  'CLOSED',
];

const ESCALATION_STATUS_OPTIONS = [
  'PENDING_ASSIGNMENT',
  'ASSIGNED',
  'IN_PROGRESS',
  'AWAITING_CLARIFICATION',
  'ANSWERED',
  'RESOLVED',
  'DISMISSED',
  'CLOSED',
];

function formatDate(iso) {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(dt);
}

export function RequestDetailModal({
  open,
  mode,
  detail,
  staffList,
  canAssign,
  loading,
  error,
  actionError,
  submitting,
  onClose,
  onAssign,
  onStatusUpdate,
  onAddNote,
}) {
  const dialogRef = useRef(null);
  const [selectedStaffId, setSelectedStaffId] = useState('');
  const [nextStatus, setNextStatus] = useState('');
  const [statusNotes, setStatusNotes] = useState('');
  const [internalNoteText, setInternalNoteText] = useState('');

  const item = mode === 'escalation' ? detail?.escalation : detail?.request;
  const internalNotes = detail?.internal_notes || [];
  const activityHistory = detail?.activity_history || [];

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

  useEffect(() => {
    if (!item) return;
    const assignedId = mode === 'escalation' ? item.assigned_to : item.assigned_staff_id;
    setSelectedStaffId(assignedId ? String(assignedId) : '');
    setNextStatus(item.status || '');
    setStatusNotes('');
    setInternalNoteText('');
  }, [item, mode]);

  if (!open) {
    return null;
  }

  const statusOptions =
    mode === 'escalation' ? ESCALATION_STATUS_OPTIONS : SPECIAL_REQUEST_STATUS_OPTIONS;
  const reference =
    mode === 'escalation' ? item?.escalation_reference : item?.request_reference;

  const handleAssignSubmit = (e) => {
    e.preventDefault();
    if (!selectedStaffId || !item) return;
    onAssign(item.id, selectedStaffId);
  };

  const handleStatusSubmit = (e) => {
    e.preventDefault();
    if (!nextStatus || !item) return;
    onStatusUpdate(item.id, nextStatus, statusNotes.trim());
    setStatusNotes('');
  };

  const handleNoteSubmit = (e) => {
    e.preventDefault();
    if (!internalNoteText.trim() || !item) return;
    onAddNote(item.id, internalNoteText.trim());
    setInternalNoteText('');
  };

  return (
    <dialog
      ref={dialogRef}
      className="attendee-dialog request-detail-dialog"
      aria-labelledby="request-detail-heading"
      onClose={onClose}
    >
      <div className="dialog-surface">
        <div className="dialog-header">
          <div>
            <p className="dialog-eyebrow">
              {mode === 'escalation' ? 'Coordinator Escalation' : 'Special Request Record'}
            </p>
            <h2 id="request-detail-heading" className="dialog-title">
              {reference || 'Loading details...'}
            </h2>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={onClose}
            aria-label="Close detail dialog"
          >
            Close
          </button>
        </div>

        <div className="dialog-body">
          {loading ? (
            <div className="admin-state-box" role="status">
              <p>Loading record details, internal notes, and audit history...</p>
            </div>
          ) : error ? (
            <div className="alert-banner alert-banner--danger" role="alert">
              <p className="alert-message">{error}</p>
            </div>
          ) : !item ? (
            <p className="admin-empty-sub">Record details unavailable.</p>
          ) : (
            <>
              {actionError && (
                <div className="alert-banner alert-banner--danger" role="alert">
                  <p className="alert-message">{actionError}</p>
                </div>
              )}

              <section className="detail-section">
                <h3 className="detail-section-title">Request Summary</h3>
                <dl className="detail-grid">
                  <div>
                    <dt>Event</dt>
                    <dd>{item.event_title || `Event #${item.event_id}`}</dd>
                  </div>
                  <div>
                    <dt>Status</dt>
                    <dd>
                      <span className="status-badge status-badge--info">{item.status}</span>
                    </dd>
                  </div>
                  <div>
                    <dt>{mode === 'escalation' ? 'Question Category' : 'Request Type'}</dt>
                    <dd>{mode === 'escalation' ? item.question_category : item.request_type}</dd>
                  </div>
                  <div>
                    <dt>{mode === 'escalation' ? 'Session ID' : 'Priority'}</dt>
                    <dd>{mode === 'escalation' ? item.session_id : item.priority}</dd>
                  </div>
                  <div>
                    <dt>Attendee</dt>
                    <dd>
                      {item.attendee_name || 'Chat Visitor'}
                      {item.registration_code ? ` (${item.registration_code})` : ''}
                    </dd>
                  </div>
                  <div>
                    <dt>Assigned To</dt>
                    <dd>{item.assigned_staff_name || 'Unassigned'}</dd>
                  </div>
                </dl>

                <div className="detail-quote-box">
                  <p className="detail-quote-label">
                    {mode === 'escalation'
                      ? 'Original Attendee Question'
                      : 'Original Attendee Request Text'}
                  </p>
                  <p className="detail-quote-text">
                    {mode === 'escalation'
                      ? item.user_question
                      : item.original_request_text || item.description}
                  </p>
                  {mode !== 'escalation' &&
                    item.original_request_text &&
                    item.original_request_text !== item.description && (
                      <p className="detail-summary-sub">
                        <strong>Extracted summary:</strong> {item.description}
                      </p>
                    )}
                </div>
              </section>

              <div className="routing-actions-grid">
                {canAssign && (
                  <form className="routing-action-card" onSubmit={handleAssignSubmit}>
                    <h3 className="detail-section-title">Staff Assignment</h3>
                    <label htmlFor="assign-staff-select" className="filter-label">
                      Assign to Staff / Coordinator
                    </label>
                    <select
                      id="assign-staff-select"
                      className="filter-input"
                      value={selectedStaffId}
                      onChange={(e) => setSelectedStaffId(e.target.value)}
                      disabled={submitting}
                    >
                      <option value="">Select staff member...</option>
                      {staffList
                        .filter(
                          (s) =>
                            s.assigned_event_id === null ||
                            Number(s.assigned_event_id) === Number(item.event_id)
                        )
                        .map((staff) => (
                          <option key={staff.id} value={staff.id}>
                            {staff.full_name} ({staff.role})
                          </option>
                        ))}
                    </select>
                    <button
                      type="submit"
                      className="btn btn-primary btn-sm"
                      disabled={submitting || !selectedStaffId}
                    >
                      Save Assignment
                    </button>
                  </form>
                )}

                <form className="routing-action-card" onSubmit={handleStatusSubmit}>
                  <h3 className="detail-section-title">Update Status</h3>
                  <label htmlFor="update-status-select" className="filter-label">
                    Workflow Status
                  </label>
                  <select
                    id="update-status-select"
                    className="filter-input"
                    value={nextStatus}
                    onChange={(e) => setNextStatus(e.target.value)}
                    disabled={submitting}
                  >
                    {statusOptions.map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                  <label htmlFor="status-notes-input" className="filter-label">
                    Optional Status Note
                  </label>
                  <input
                    id="status-notes-input"
                    type="text"
                    className="filter-input"
                    value={statusNotes}
                    onChange={(e) => setStatusNotes(e.target.value)}
                    placeholder="Reason or action taken..."
                    disabled={submitting}
                  />
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm"
                    disabled={submitting || !nextStatus}
                  >
                    Update Status
                  </button>
                </form>
              </div>

              <section className="detail-section">
                <h3 className="detail-section-title">Internal Staff Notes (Staff-Only)</h3>
                {internalNotes.length === 0 ? (
                  <p className="admin-empty-sub">No internal staff notes added yet.</p>
                ) : (
                  <ul className="internal-notes-list">
                    {internalNotes.map((note) => (
                      <li key={note.id} className="internal-note-item">
                        <div className="internal-note-meta">
                          <strong>{note.author_name}</strong> ({note.author_role}) &middot;{' '}
                          <span>{formatDate(note.created_at)}</span>
                        </div>
                        <p className="internal-note-body">{note.note_text}</p>
                      </li>
                    ))}
                  </ul>
                )}

                <form className="internal-note-form" onSubmit={handleNoteSubmit}>
                  <label htmlFor="new-internal-note" className="filter-label">
                    Add Internal Staff Note
                  </label>
                  <textarea
                    id="new-internal-note"
                    rows={2}
                    className="filter-input"
                    value={internalNoteText}
                    onChange={(e) => setInternalNoteText(e.target.value)}
                    placeholder="Document internal coordination updates..."
                    disabled={submitting}
                  />
                  <div>
                    <button
                      type="submit"
                      className="btn btn-secondary btn-sm"
                      disabled={submitting || !internalNoteText.trim()}
                    >
                      Add Internal Note
                    </button>
                  </div>
                </form>
              </section>

              <section className="detail-section">
                <h3 className="detail-section-title">Activity Audit History</h3>
                {activityHistory.length === 0 ? (
                  <p className="admin-empty-sub">No activity history recorded yet.</p>
                ) : (
                  <ul className="audit-history-list">
                    {activityHistory.map((ev) => (
                      <li key={ev.id} className="audit-history-item">
                        <span className="audit-action-badge">{ev.action}</span>
                        <span className="audit-desc">
                          {ev.previous_value ? `${ev.previous_value} -> ` : ''}
                          {ev.new_value || ''}
                        </span>
                        <span className="audit-meta">
                          by {ev.actor_name} &middot; {formatDate(ev.created_at)}
                        </span>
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
