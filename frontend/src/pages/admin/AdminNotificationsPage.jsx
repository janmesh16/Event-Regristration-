import { useCallback, useEffect, useState } from 'react';
import { AdminHeader } from '../../components/admin/AdminHeader';
import { AdminSidebar } from '../../components/admin/AdminSidebar';
import { DashboardCard } from '../../components/admin/DashboardCard';
import { NotificationDetailModal } from '../../components/admin/NotificationDetailModal';
import { Pagination } from '../../components/admin/Pagination';
import {
  fetchAdminNotifications,
  fetchNotificationDetail,
  processDueNotifications,
  retryAdminNotification,
} from '../../services/adminService';

function formatShortDate(iso) {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(dt);
}

function getStatusTone(status) {
  if (status === 'sent') return 'success';
  if (status === 'failed') return 'danger';
  if (status === 'retry_scheduled' || status === 'pending' || status === 'processing') {
    return 'warning';
  }
  return 'info';
}

export function AdminNotificationsPage({
  admin,
  currentPath,
  onNavigate,
  onLogout,
  onUnauthorized,
}) {
  const canRetry = admin?.role === 'COORDINATOR' || admin?.role === 'SUPER_ADMIN';

  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [data, setData] = useState({ notifications: [], pagination: {}, summary: {} });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [bannerMessage, setBannerMessage] = useState('');

  const [filters, setFilters] = useState({
    page: 1,
    limit: 15,
    notificationType: '',
    deliveryStatus: '',
    dateFrom: '',
    dateTo: '',
    search: '',
  });

  const [detailOpen, setDetailOpen] = useState(false);
  const [detailPayload, setDetailPayload] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [actionError, setActionError] = useState('');
  const [retrying, setRetrying] = useState(false);

  useEffect(() => {
    document.title = 'Notifications | EventFlow Admin';
  }, []);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    setError('');
    const res = await fetchAdminNotifications({
      page: filters.page,
      limit: filters.limit,
      notificationType: filters.notificationType,
      deliveryStatus: filters.deliveryStatus,
      dateFrom: filters.dateFrom,
      dateTo: filters.dateTo,
      search: filters.search,
    });

    if (!res.ok) {
      if (res.status === 401) {
        onUnauthorized?.();
        return;
      }
      setError(res.message || 'Unable to load notification logs.');
    } else if (res.data) {
      setData(res.data);
    }
    setLoading(false);
  }, [filters, onUnauthorized]);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const openDetail = async (id) => {
    setDetailOpen(true);
    setDetailLoading(true);
    setDetailError('');
    setActionError('');
    const res = await fetchNotificationDetail(id);
    if (!res.ok) {
      if (res.status === 401) {
        onUnauthorized?.();
        return;
      }
      setDetailError(res.message || 'Unable to load notification details.');
    } else {
      setDetailPayload(res.data);
    }
    setDetailLoading(false);
  };

  const handleRetry = async (id) => {
    setRetrying(true);
    setActionError('');
    setBannerMessage('');
    const res = await retryAdminNotification(id);
    if (!res.ok) {
      setActionError(res.message || 'Unable to retry notification delivery.');
    } else {
      setDetailPayload(res.data);
      setBannerMessage(
        `Notification ${res.data?.notification?.notification_reference || id} processed (${res.data?.notification?.delivery_status}).`
      );
      await loadNotifications();
    }
    setRetrying(false);
  };

  const handleProcessDue = async () => {
    setRetrying(true);
    setBannerMessage('');
    setError('');
    const res = await processDueNotifications();
    if (!res.ok) {
      setError(res.message || 'Unable to process due notifications.');
    } else {
      setBannerMessage(`Processed ${res.data?.count || 0} queued notification(s).`);
      await loadNotifications();
    }
    setRetrying(false);
  };

  const summary = data.summary || {};
  const rows = data.notifications || [];
  const pagination = data.pagination || {};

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
          title="Notifications & Delivery Monitoring"
          admin={admin}
          onLogout={onLogout}
          mobileNavOpen={mobileNavOpen}
          onToggleMobileNav={() => setMobileNavOpen((prev) => !prev)}
        />

        <main className="admin-content">
          <section aria-label="Notification delivery metrics" className="kpi-grid">
            <DashboardCard
              title="Total Notifications"
              value={summary.total_notifications || 0}
              subtitle="Recorded in outbox log"
            />
            <DashboardCard
              title="Pending Notifications"
              value={summary.pending_notifications || 0}
              subtitle="Queued or processing"
              tone={summary.pending_notifications ? 'warning' : 'default'}
            />
            <DashboardCard
              title="Successfully Sent"
              value={summary.sent_notifications || 0}
              subtitle="Confirmed by provider"
              tone="success"
            />
            <DashboardCard
              title="Failed Notifications"
              value={summary.failed_notifications || 0}
              subtitle="Permanent or max retries reached"
              tone={summary.failed_notifications ? 'warning' : 'default'}
            />
            <DashboardCard
              title="Retry Scheduled"
              value={summary.retry_scheduled_notifications || 0}
              subtitle="Awaiting transient backoff"
            />
          </section>

          {bannerMessage && (
            <div className="alert-banner alert-banner--success" role="status">
              <p className="alert-message">{bannerMessage}</p>
            </div>
          )}

          <section className="admin-panel" aria-labelledby="notifications-table-heading">
            <div className="admin-panel-header">
              <h2 id="notifications-table-heading" className="admin-panel-title">
                Notification Outbox History
              </h2>
              {canRetry && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={retrying}
                  onClick={handleProcessDue}
                >
                  Process Due Queue
                </button>
              )}
            </div>

            <div className="filters-grid routing-filters-grid">
              <div className="filter-field filter-field--wide">
                <label htmlFor="notif-search" className="filter-label">
                  Search
                </label>
                <input
                  id="notif-search"
                  type="search"
                  className="filter-input"
                  value={filters.search}
                  placeholder="Reference ID, subject, registration or request ref..."
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, page: 1, search: e.target.value }))
                  }
                />
              </div>

              <div className="filter-field">
                <label htmlFor="notif-type" className="filter-label">
                  Type
                </label>
                <select
                  id="notif-type"
                  className="filter-input"
                  value={filters.notificationType}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, page: 1, notificationType: e.target.value }))
                  }
                >
                  <option value="">All Types</option>
                  <option value="REGISTRATION_ACK">REGISTRATION_ACK</option>
                  <option value="SPECIAL_REQUEST_RECEIVED">SPECIAL_REQUEST_RECEIVED</option>
                  <option value="STAFF_REQUEST_ALERT">STAFF_REQUEST_ALERT</option>
                  <option value="ESCALATION_CREATED">ESCALATION_CREATED</option>
                  <option value="REQUEST_ASSIGNED">REQUEST_ASSIGNED</option>
                  <option value="REQUEST_STATUS_UPDATE">REQUEST_STATUS_UPDATE</option>
                </select>
              </div>

              <div className="filter-field">
                <label htmlFor="notif-status" className="filter-label">
                  Delivery Status
                </label>
                <select
                  id="notif-status"
                  className="filter-input"
                  value={filters.deliveryStatus}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, page: 1, deliveryStatus: e.target.value }))
                  }
                >
                  <option value="">All Statuses</option>
                  <option value="pending">pending</option>
                  <option value="processing">processing</option>
                  <option value="sent">sent</option>
                  <option value="retry_scheduled">retry_scheduled</option>
                  <option value="failed">failed</option>
                  <option value="cancelled">cancelled</option>
                </select>
              </div>

              <div className="filter-field">
                <label htmlFor="notif-date-from" className="filter-label">
                  From Date
                </label>
                <input
                  id="notif-date-from"
                  type="date"
                  className="filter-input"
                  value={filters.dateFrom}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, page: 1, dateFrom: e.target.value }))
                  }
                />
              </div>

              <div className="filter-field">
                <label htmlFor="notif-date-to" className="filter-label">
                  To Date
                </label>
                <input
                  id="notif-date-to"
                  type="date"
                  className="filter-input"
                  value={filters.dateTo}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, page: 1, dateTo: e.target.value }))
                  }
                />
              </div>
            </div>

            {error && (
              <div className="alert-banner alert-banner--danger" role="alert">
                <p className="alert-message">{error}</p>
              </div>
            )}

            {loading ? (
              <div className="admin-state-box" role="status">
                <p>Loading notification delivery logs...</p>
              </div>
            ) : rows.length === 0 ? (
              <div className="admin-state-box">
                <p>No notification records found matching the active filters.</p>
              </div>
            ) : (
              <div className="admin-table-wrapper" tabIndex={0}>
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th scope="col">Reference</th>
                      <th scope="col">Type &amp; Subject</th>
                      <th scope="col">Recipient</th>
                      <th scope="col">Linked Record</th>
                      <th scope="col">Status</th>
                      <th scope="col">Last Attempt</th>
                      <th scope="col">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => (
                      <tr key={row.id}>
                        <td>
                          <strong>{row.notification_reference}</strong>
                          <div className="table-subtext">{formatShortDate(row.created_at)}</div>
                        </td>
                        <td>
                          <div className="table-tag">{row.notification_type}</div>
                          <div className="table-truncate">{row.subject}</div>
                        </td>
                        <td>{row.recipient_masked}</td>
                        <td>
                          <div>{row.related_reference || '—'}</div>
                          <div className="table-subtext">{row.event_title}</div>
                        </td>
                        <td>
                          <span
                            className={`status-badge status-badge--${getStatusTone(row.delivery_status)}`}
                          >
                            {row.delivery_status}
                          </span>
                        </td>
                        <td>{formatShortDate(row.last_attempt_at || row.sent_at)}</td>
                        <td>
                          <div className="panel-header-actions">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => openDetail(row.id)}
                            >
                              Details
                            </button>
                            {canRetry &&
                              row.delivery_status !== 'sent' &&
                              row.delivery_status !== 'cancelled' &&
                              row.retry_count < row.max_retries && (
                                <button
                                  type="button"
                                  className="btn btn-primary btn-sm"
                                  disabled={retrying}
                                  onClick={() => handleRetry(row.id)}
                                >
                                  Retry
                                </button>
                              )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <Pagination
              page={pagination.page || 1}
              totalPages={pagination.total_pages || 1}
              totalItems={pagination.total_items || 0}
              onPageChange={(nextPage) => setFilters((prev) => ({ ...prev, page: nextPage }))}
            />
          </section>
        </main>
      </div>

      <NotificationDetailModal
        open={detailOpen}
        detail={detailPayload}
        canRetry={canRetry}
        loading={detailLoading}
        error={detailError}
        actionError={actionError}
        retrying={retrying}
        onClose={() => setDetailOpen(false)}
        onRetry={handleRetry}
      />
    </div>
  );
}
