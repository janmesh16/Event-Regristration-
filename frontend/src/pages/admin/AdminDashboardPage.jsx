import { useCallback, useEffect, useState } from 'react';
import { AdminHeader } from '../../components/admin/AdminHeader';
import { AdminSidebar } from '../../components/admin/AdminSidebar';
import { DashboardCard } from '../../components/admin/DashboardCard';
import { fetchDashboardSummary } from '../../services/adminService';

function formatRecentDate(iso) {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(dt);
}

export function AdminDashboardPage({
  admin,
  currentPath,
  onNavigate,
  onLogout,
  onUnauthorized,
}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  useEffect(() => {
    document.title = 'Dashboard | EventFlow Admin';
  }, []);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    setError('');
    const res = await fetchDashboardSummary();
    if (res.ok && res.data) {
      setData(res.data);
    } else if (res.status === 401 || res.status === 403) {
      onUnauthorized?.();
    } else {
      setError(res.message || 'Unable to load dashboard statistics.');
    }
    setLoading(false);
  }, [onUnauthorized]);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  const summary = data?.summary || {
    total_registrations: 0,
    total_capacity: 0,
    available_seats: 0,
    total_events: 0,
    pending_special_requests: 0,
  };
  const events = data?.events || [];
  const recent = data?.recent_registrations || [];
  const trends = data?.registration_trends || [];
  const maxTrendCount = Math.max(1, ...trends.map((t) => t.confirmed_count));

  return (
    <div className="admin-shell">
      <AdminSidebar
        currentPath={currentPath}
        onNavigate={onNavigate}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
      />

      <div className="admin-main-area">
        <AdminHeader
          title="Organizer Dashboard"
          admin={admin}
          onLogout={onLogout}
          mobileNavOpen={mobileNavOpen}
          onToggleMobileNav={() => setMobileNavOpen((prev) => !prev)}
        />

        <main className="admin-content">
          {error && (
            <div className="alert-banner alert-banner--danger" role="alert">
              <div className="alert-icon" aria-hidden="true">
                !
              </div>
              <div className="alert-content">
                <p className="alert-title">Dashboard Error</p>
                <p className="alert-message">{error}</p>
                <div className="alert-actions">
                  <button type="button" className="btn btn-secondary btn-sm" onClick={loadSummary}>
                    Retry
                  </button>
                </div>
              </div>
            </div>
          )}

          {loading && !data ? (
            <div className="admin-state-box" role="status">
              <p>Loading live database metrics...</p>
            </div>
          ) : (
            <>
              <section aria-label="Registration summary statistics" className="kpi-grid">
                <DashboardCard
                  title="Total Registrations"
                  value={summary.total_registrations}
                  subtitle="Confirmed attendees across events"
                  tone="success"
                />
                <DashboardCard
                  title="Event Capacity"
                  value={summary.total_capacity}
                  subtitle={`${summary.total_registrations} confirmed / ${summary.total_capacity} total seats`}
                />
                <DashboardCard
                  title="Available Seats"
                  value={summary.available_seats}
                  subtitle="Remaining open capacity"
                />
                <DashboardCard
                  title="Total Events"
                  value={summary.total_events}
                  subtitle="Events managed in MySQL"
                />
                <DashboardCard
                  title="Pending Special Requests"
                  value={summary.pending_special_requests}
                  subtitle={`${summary.unassigned_requests || 0} unassigned requests`}
                  tone="warning"
                />
                <DashboardCard
                  title="Open Escalations"
                  value={summary.open_escalations || 0}
                  subtitle={`${summary.unread_alerts || 0} unread staff alerts`}
                  tone={summary.open_escalations ? 'warning' : 'default'}
                />
              </section>

              <section className="admin-panel" aria-labelledby="event-overview-heading">
                <div className="admin-panel-header">
                  <h2 id="event-overview-heading" className="admin-panel-title">
                    Event Overview
                  </h2>
                  <div className="panel-header-actions">
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => onNavigate('/admin/requests')}
                    >
                      Requests &amp; Escalations
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => onNavigate('/admin/attendees')}
                    >
                      Manage Attendees
                    </button>
                  </div>
                </div>

                {events.length === 0 ? (
                  <p className="admin-empty-sub">No events found in the database.</p>
                ) : (
                  <div
                    tabIndex={0}
                    role="region"
                    aria-labelledby="event-overview-heading"
                    className="admin-table-wrapper"
                  >
                    <table className="admin-table">
                      <thead>
                        <tr>
                          <th scope="col">Code</th>
                          <th scope="col">Event Title</th>
                          <th scope="col">Venue</th>
                          <th scope="col">Confirmed</th>
                          <th scope="col">Capacity</th>
                          <th scope="col">Available</th>
                          <th scope="col">Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {events.map((ev) => (
                          <tr key={ev.id}>
                            <th scope="row" className="cell-code">
                              {ev.event_code}
                            </th>
                            <td data-label="Title">{ev.title}</td>
                            <td data-label="Venue">{ev.venue_name}</td>
                            <td data-label="Confirmed">{ev.confirmed_count}</td>
                            <td data-label="Capacity">{ev.max_capacity}</td>
                            <td data-label="Available">{ev.available_seats}</td>
                            <td data-label="Status">
                              <span
                                className={`status-pill ${
                                  ev.status === 'OPEN' ? 'status-pill--open' : 'status-pill--neutral'
                                }`}
                              >
                                {ev.status}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              <div className="dashboard-split-grid">
                <section className="admin-panel" aria-labelledby="recent-activity-heading">
                  <div className="admin-panel-header">
                    <h2 id="recent-activity-heading" className="admin-panel-title">
                      Recent Registration Activity
                    </h2>
                  </div>
                  {recent.length === 0 ? (
                    <p className="admin-empty-sub">No attendee registrations recorded yet.</p>
                  ) : (
                    <ul className="recent-list">
                      {recent.map((item) => (
                        <li key={item.id} className="recent-item">
                          <div>
                            <p className="recent-item-name">
                              {item.full_name}{' '}
                              <span className="cell-code">({item.registration_code})</span>
                            </p>
                            <p className="recent-item-meta">
                              {item.email} &middot; {item.event_title}
                            </p>
                          </div>
                          <span className="recent-item-meta">
                            {formatRecentDate(item.registered_at)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                <section className="admin-panel" aria-labelledby="trends-heading">
                  <div className="admin-panel-header">
                    <h2 id="trends-heading" className="admin-panel-title">
                      Daily Registration Trend (Last 14 Days)
                    </h2>
                  </div>
                  {trends.length === 0 ? (
                    <p className="admin-empty-sub">
                      No registration trend points yet. Counts appear automatically as registrations
                      are confirmed.
                    </p>
                  ) : (
                    <div className="trend-bars">
                      {trends.map((point) => (
                        <div key={point.date} className="trend-row">
                          <span>{point.date}</span>
                          <div className="trend-track" aria-hidden="true">
                            <div
                              className="trend-fill"
                              style={{
                                width: `${Math.round((point.confirmed_count / maxTrendCount) * 100)}%`,
                              }}
                            />
                          </div>
                          <strong>{point.confirmed_count}</strong>
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  );
}
