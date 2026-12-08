function formatDateTime(iso) {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(dt);
}

export function AttendeeTable({ items, loading, error, onSelectAttendee, onRetry }) {
  if (error) {
    return (
      <div className="alert-banner alert-banner--danger" role="alert">
        <div className="alert-icon" aria-hidden="true">
          !
        </div>
        <div className="alert-content">
          <p className="alert-title">Could not load attendees</p>
          <p className="alert-message">{error}</p>
          {onRetry && (
            <div className="alert-actions">
              <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
                Retry
              </button>
            </div>
          )}
        </div>
      </div>
    );
  }

  if (loading && items.length === 0) {
    return (
      <div className="admin-state-box" role="status" aria-live="polite">
        <p>Loading registered attendees from database...</p>
      </div>
    );
  }

  if (!loading && items.length === 0) {
    return (
      <div className="admin-state-box">
        <p className="admin-empty-title">No matching attendees found</p>
        <p className="admin-empty-sub">
          Adjust your search query or filters, or wait for new attendee registrations.
        </p>
      </div>
    );
  }

  return (
    <div
      tabIndex={0}
      role="region"
      aria-labelledby="attendees-table-caption"
      className="admin-table-wrapper"
    >
      <table className="admin-table">
        <caption id="attendees-table-caption" className="visually-hidden">
          Registered attendees directory
        </caption>
        <thead>
          <tr>
            <th scope="col">Registration ID</th>
            <th scope="col">Attendee Name</th>
            <th scope="col">Email Address</th>
            <th scope="col">College / Organization</th>
            <th scope="col">Contact Number</th>
            <th scope="col">Event</th>
            <th scope="col">Registered At</th>
            <th scope="col">Status</th>
            <th scope="col">Details</th>
          </tr>
        </thead>
        <tbody>
          {items.map((row) => (
            <tr key={row.id}>
              <th scope="row" className="cell-code">
                {row.registration_code}
              </th>
              <td data-label="Attendee Name">{row.full_name}</td>
              <td data-label="Email Address">{row.email}</td>
              <td data-label="Organization">{row.organization || '—'}</td>
              <td data-label="Contact">{row.phone || '—'}</td>
              <td data-label="Event">{row.event_title}</td>
              <td data-label="Registered At">{formatDateTime(row.registered_at)}</td>
              <td data-label="Status">
                <span
                  className={`status-pill ${
                    row.registration_status === 'CONFIRMED'
                      ? 'status-pill--open'
                      : 'status-pill--closed'
                  }`}
                >
                  {row.registration_status}
                </span>
              </td>
              <td data-label="Actions">
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => onSelectAttendee(row.id)}
                >
                  View Details
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
