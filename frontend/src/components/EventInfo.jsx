function formatEventDateRange(startIso, endIso, timezone) {
  if (!startIso) return { dateLabel: 'Date to be announced', timeLabel: 'Timing to be announced' };

  const start = new Date(startIso);
  const end = endIso ? new Date(endIso) : null;
  if (Number.isNaN(start.getTime())) {
    return { dateLabel: 'Date to be announced', timeLabel: 'Timing to be announced' };
  }

  const tzOptions = timezone ? { timeZone: timezone } : {};
  const dateLabel = new Intl.DateTimeFormat('en-US', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    ...tzOptions,
  }).format(start);

  const timeFormatter = new Intl.DateTimeFormat('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    ...tzOptions,
  });

  const startTime = timeFormatter.format(start);
  const endTime = end && !Number.isNaN(end.getTime()) ? timeFormatter.format(end) : '';
  const tzSuffix = timezone ? ` (${timezone})` : '';

  return {
    dateLabel,
    timeLabel: endTime ? `${startTime} – ${endTime}${tzSuffix}` : `${startTime}${tzSuffix}`,
  };
}

const STATUS_LABELS = {
  OPEN: { text: 'Registration Open', tone: 'open' },
  FULL: { text: 'Capacity Full', tone: 'closed' },
  CLOSED: { text: 'Registration Closed', tone: 'closed' },
  DRAFT: { text: 'Upcoming Preview', tone: 'neutral' },
  CANCELLED: { text: 'Event Cancelled', tone: 'closed' },
};

export function EventInfo({ event, loading, isSample }) {
  const { dateLabel, timeLabel } = formatEventDateRange(
    event?.start_time,
    event?.end_time,
    event?.timezone
  );
  const statusInfo = STATUS_LABELS[event?.status] || STATUS_LABELS.OPEN;

  return (
    <section className="event-card" aria-labelledby="event-title">
      <div className="event-badges">
        <span className={`status-pill status-pill--${statusInfo.tone}`}>
          <span className="status-dot" aria-hidden="true" />
          {statusInfo.text}
        </span>

        {isSample && (
          <span className="sample-pill">
            Sample Event Data (Replace via Backend)
          </span>
        )}
      </div>

      <h1 id="event-title" className="event-title">
        {event?.title || 'Event Registration'}
      </h1>

      <p className="event-description">
        {loading
          ? 'Loading approved event details...'
          : event?.description}
      </p>

      <dl className="event-meta-list">
        <div className="event-meta-item">
          <dt className="event-meta-term">
            <span className="meta-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="4" width="18" height="18" rx="2" />
                <path d="M16 2v4M8 2v4M3 10h18" />
              </svg>
            </span>
            Event Date
          </dt>
          <dd className="event-meta-value">{dateLabel}</dd>
        </div>

        <div className="event-meta-item">
          <dt className="event-meta-term">
            <span className="meta-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="12" cy="12" r="9" />
                <path d="M12 7v5l3 2" />
              </svg>
            </span>
            Timing
          </dt>
          <dd className="event-meta-value">{timeLabel}</dd>
        </div>

        <div className="event-meta-item">
          <dt className="event-meta-term">
            <span className="meta-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M12 21s-6-5.33-6-10a6 6 0 1 1 12 0c0 4.67-6 10-6 10Z" />
                <circle cx="12" cy="11" r="2" />
              </svg>
            </span>
            Venue
          </dt>
          <dd className="event-meta-value">{event?.venue_name || 'Venue to be confirmed'}</dd>
        </div>

        {typeof event?.seats_remaining === 'number' && (
          <div className="event-meta-item">
            <dt className="event-meta-term">
              <span className="meta-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
                  <circle cx="9" cy="7" r="4" />
                  <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
                </svg>
              </span>
              Availability
            </dt>
            <dd className="event-meta-value">
              {event.seats_remaining} of {event.max_capacity} seats remaining
            </dd>
          </div>
        )}
      </dl>

      <div className="event-note-box">
        <p className="event-note-title">Registration &amp; Accessibility</p>
        <p className="event-note-text">
          Mandatory fields are marked with <span aria-hidden="true">*</span>. Optional
          accessibility or dietary notes are forwarded to event coordinators for review.
        </p>
      </div>
    </section>
  );
}
