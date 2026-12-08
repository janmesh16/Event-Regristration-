export function AttendeeFilters({
  filters,
  eventOptions,
  loading,
  onFilterChange,
  onApply,
  onReset,
}) {
  const handleSubmit = (e) => {
    e.preventDefault();
    onApply();
  };

  return (
    <div role="search">
      <form
        className="filters-card"
        onSubmit={handleSubmit}
        aria-label="Search and filter attendees"
      >
        <div className="filters-grid">
          <div className="filter-field filter-field--wide">
            <label htmlFor="admin-attendee-search" className="field-label">
              Search Attendees
            </label>
            <input
              id="admin-attendee-search"
              name="search"
              type="search"
              className="field-control"
              placeholder="Name, email address, or registration ID (e.g., REG-...)"
              value={filters.search}
              onChange={(e) => onFilterChange('search', e.target.value)}
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
            />
          </div>

          <div className="filter-field">
            <label htmlFor="admin-filter-event" className="field-label">
              Event
            </label>
            <select
              id="admin-filter-event"
              name="eventId"
              className="field-control"
              value={filters.eventId}
              onChange={(e) => onFilterChange('eventId', e.target.value)}
            >
              <option value="">All Events</option>
              {eventOptions.map((ev) => (
                <option key={ev.id} value={String(ev.id)}>
                  {ev.title}
                </option>
              ))}
            </select>
          </div>

          <div className="filter-field">
            <label htmlFor="admin-filter-status" className="field-label">
              Registration Status
            </label>
            <select
              id="admin-filter-status"
              name="status"
              className="field-control"
              value={filters.status}
              onChange={(e) => onFilterChange('status', e.target.value)}
            >
              <option value="">All Statuses</option>
              <option value="CONFIRMED">Confirmed</option>
              <option value="CANCELLED">Cancelled</option>
            </select>
          </div>

          <div className="filter-field">
            <label htmlFor="admin-filter-date-from" className="field-label">
              Registered From
            </label>
            <input
              id="admin-filter-date-from"
              name="dateFrom"
              type="date"
              className="field-control"
              value={filters.dateFrom}
              onChange={(e) => onFilterChange('dateFrom', e.target.value)}
            />
          </div>

          <div className="filter-field">
            <label htmlFor="admin-filter-date-to" className="field-label">
              Registered To
            </label>
            <input
              id="admin-filter-date-to"
              name="dateTo"
              type="date"
              className="field-control"
              value={filters.dateTo}
              onChange={(e) => onFilterChange('dateTo', e.target.value)}
            />
          </div>
        </div>

        <div className="filters-actions">
          <button type="submit" className="btn btn-primary btn-sm" disabled={loading}>
            Apply Filters
          </button>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={onReset}
            disabled={loading}
          >
            Reset Filters
          </button>
        </div>
      </form>
    </div>
  );
}
