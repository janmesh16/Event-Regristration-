import { useCallback, useEffect, useState } from 'react';
import { AdminHeader } from '../../components/admin/AdminHeader';
import { AdminSidebar } from '../../components/admin/AdminSidebar';
import { DashboardCard } from '../../components/admin/DashboardCard';
import { Pagination } from '../../components/admin/Pagination';
import { RequestDetailModal } from '../../components/admin/RequestDetailModal';
import {
  addEscalationNote,
  addSpecialRequestNote,
  assignEscalation,
  assignSpecialRequest,
  fetchEscalationDetail,
  fetchEscalations,
  fetchInternalAlerts,
  fetchSpecialRequestDetail,
  fetchSpecialRequests,
  fetchStaffUsers,
  markInternalAlertRead,
  updateEscalationStatus,
  updateSpecialRequestStatus,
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

function getPriorityTone(priority) {
  if (priority === 'URGENT' || priority === 'HIGH') return 'danger';
  if (priority === 'MEDIUM') return 'warning';
  return 'info';
}

export function RequestsEscalationsPage({
  admin,
  currentPath,
  onNavigate,
  onLogout,
  onUnauthorized,
}) {
  const isCoordinatorOrAdmin = admin?.role === 'COORDINATOR' || admin?.role === 'SUPER_ADMIN';

  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [activeTab, setActiveTab] = useState('requests');
  const [requestsData, setRequestsData] = useState({ requests: [], pagination: {}, summary: {} });
  const [escalationsData, setEscalationsData] = useState({ escalations: [], pagination: {} });
  const [alerts, setAlerts] = useState([]);
  const [unreadAlerts, setUnreadAlerts] = useState(0);
  const [staffList, setStaffList] = useState([]);

  const [filters, setFilters] = useState({
    page: 1,
    limit: 15,
    status: '',
    requestType: '',
    priority: '',
    assigned: '',
    search: '',
  });

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [detailOpen, setDetailOpen] = useState(false);
  const [detailMode, setDetailMode] = useState('request');
  const [detailPayload, setDetailPayload] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [actionError, setActionError] = useState('');
  const [submittingAction, setSubmittingAction] = useState(false);

  useEffect(() => {
    document.title = 'Requests & Escalations | EventFlow Admin';
  }, []);

  const handleAuthError = useCallback(
    (res) => {
      if (res.status === 401) {
        onUnauthorized?.();
        return true;
      }
      return false;
    },
    [onUnauthorized]
  );

  const loadWorkspaceData = useCallback(async () => {
    setLoading(true);
    setError('');

    const [reqRes, alertsRes, staffRes] = await Promise.all([
      activeTab === 'requests'
        ? fetchSpecialRequests({
            page: filters.page,
            limit: filters.limit,
            status: filters.status,
            requestType: filters.requestType,
            priority: filters.priority,
            assignedStaffId: filters.assigned,
            search: filters.search,
          })
        : Promise.resolve({ ok: true, data: null }),
      fetchInternalAlerts({ isRead: false }),
      fetchStaffUsers(),
    ]);

    if (!reqRes.ok) {
      if (handleAuthError(reqRes)) return;
      setError(reqRes.message || 'Unable to load requests.');
    } else if (reqRes.data) {
      setRequestsData(reqRes.data);
    }

    if (activeTab === 'escalations' && isCoordinatorOrAdmin) {
      const escRes = await fetchEscalations({
        page: filters.page,
        limit: filters.limit,
        status: filters.status,
        assignedTo: filters.assigned,
        search: filters.search,
      });
      if (!escRes.ok) {
        if (handleAuthError(escRes)) return;
        setError(escRes.message || 'Unable to load escalations.');
      } else if (escRes.data) {
        setEscalationsData(escRes.data);
        if (escRes.data.summary) {
          setRequestsData((prev) => ({ ...prev, summary: escRes.data.summary }));
        }
      }
    }

    if (alertsRes.ok && alertsRes.data) {
      setAlerts(alertsRes.data.alerts || []);
      setUnreadAlerts(alertsRes.data.unread_count || 0);
    }
    if (staffRes.ok && staffRes.data) {
      setStaffList(staffRes.data.staff || []);
    }

    setLoading(false);
  }, [activeTab, filters, handleAuthError, isCoordinatorOrAdmin]);

  useEffect(() => {
    loadWorkspaceData();
  }, [loadWorkspaceData]);

  const handleTabChange = (nextTab) => {
    setActiveTab(nextTab);
    setFilters({
      page: 1,
      limit: 15,
      status: '',
      requestType: '',
      priority: '',
      assigned: '',
      search: '',
    });
  };

  const openDetailModal = async (mode, id) => {
    setDetailMode(mode);
    setDetailOpen(true);
    setDetailLoading(true);
    setDetailError('');
    setActionError('');

    const res =
      mode === 'escalation'
        ? await fetchEscalationDetail(id)
        : await fetchSpecialRequestDetail(id);

    if (!res.ok) {
      if (handleAuthError(res)) return;
      setDetailError(res.message || 'Unable to load record details.');
    } else {
      setDetailPayload(res.data);
    }
    setDetailLoading(false);
  };

  const refreshOpenDetail = async (mode, id) => {
    const res =
      mode === 'escalation'
        ? await fetchEscalationDetail(id)
        : await fetchSpecialRequestDetail(id);
    if (res.ok && res.data) {
      setDetailPayload(res.data);
    }
    await loadWorkspaceData();
  };

  const handleAssign = async (id, staffId) => {
    setSubmittingAction(true);
    setActionError('');
    const res =
      detailMode === 'escalation'
        ? await assignEscalation(id, staffId)
        : await assignSpecialRequest(id, staffId);
    if (!res.ok) {
      setActionError(res.message || 'Failed to assign staff member.');
    } else {
      await refreshOpenDetail(detailMode, id);
    }
    setSubmittingAction(false);
  };

  const handleStatusUpdate = async (id, status, notes) => {
    setSubmittingAction(true);
    setActionError('');
    const res =
      detailMode === 'escalation'
        ? await updateEscalationStatus(id, { status, notes })
        : await updateSpecialRequestStatus(id, { status, notes });
    if (!res.ok) {
      setActionError(res.message || 'Invalid status transition or update error.');
    } else {
      await refreshOpenDetail(detailMode, id);
    }
    setSubmittingAction(false);
  };

  const handleAddNote = async (id, noteText) => {
    setSubmittingAction(true);
    setActionError('');
    const res =
      detailMode === 'escalation'
        ? await addEscalationNote(id, noteText)
        : await addSpecialRequestNote(id, noteText);
    if (!res.ok) {
      setActionError(res.message || 'Unable to add internal note.');
    } else {
      await refreshOpenDetail(detailMode, id);
    }
    setSubmittingAction(false);
  };

  const handleMarkAlertRead = async (alertId) => {
    const res = await markInternalAlertRead(alertId);
    if (res.ok) {
      await loadWorkspaceData();
    }
  };

  const summary = requestsData.summary || {};
  const activeRows =
    activeTab === 'escalations' ? escalationsData.escalations || [] : requestsData.requests || [];
  const activePagination =
    activeTab === 'escalations' ? escalationsData.pagination || {} : requestsData.pagination || {};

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
          title="Special Requests & Escalations"
          admin={admin}
          onLogout={onLogout}
          mobileNavOpen={mobileNavOpen}
          onToggleMobileNav={() => setMobileNavOpen((prev) => !prev)}
        />

        <main className="admin-content">
          <section aria-label="Routing and escalation metrics" className="kpi-grid">
            <DashboardCard
              title="Total Special Requests"
              value={summary.total_special_requests || 0}
              subtitle="Routed accommodation records"
            />
            <DashboardCard
              title="Unassigned Requests"
              value={summary.unassigned_requests || 0}
              subtitle="Awaiting staff assignment"
              tone={summary.unassigned_requests ? 'warning' : 'default'}
            />
            <DashboardCard
              title="In Progress"
              value={summary.in_progress_requests || 0}
              subtitle="Assigned or awaiting attendee"
            />
            <DashboardCard
              title="Resolved Requests"
              value={summary.resolved_requests || 0}
              subtitle="Completed or approved"
              tone="success"
            />
            <DashboardCard
              title="Open Escalations"
              value={summary.open_escalations || 0}
              subtitle={`${summary.total_escalations || 0} total escalated questions`}
              tone={summary.open_escalations ? 'warning' : 'default'}
            />
          </section>

          {alerts.length > 0 && (
            <section className="admin-panel alerts-panel" aria-labelledby="internal-alerts-heading">
              <div className="admin-panel-header">
                <h2 id="internal-alerts-heading" className="admin-panel-title">
                  Unread Staff Alerts ({unreadAlerts})
                </h2>
              </div>
              <ul className="internal-alerts-list">
                {alerts.slice(0, 5).map((alert) => (
                  <li key={alert.id} className="internal-alert-item">
                    <div>
                      <strong>{alert.title}</strong>
                      <p className="alert-meta-sub">
                        {alert.event_title} &middot; Target: {alert.target_role} &middot;{' '}
                        {formatShortDate(alert.created_at)}
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => handleMarkAlertRead(alert.id)}
                    >
                      Mark Read
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section className="admin-panel" aria-label="Request and escalation queues">
            <div className="routing-tabs-bar" role="tablist" aria-label="Queue selector">
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === 'requests'}
                className={`routing-tab-btn ${activeTab === 'requests' ? 'routing-tab-btn--active' : ''}`}
                onClick={() => handleTabChange('requests')}
              >
                Special Requests Queue
              </button>
              {isCoordinatorOrAdmin && (
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === 'escalations'}
                  className={`routing-tab-btn ${activeTab === 'escalations' ? 'routing-tab-btn--active' : ''}`}
                  onClick={() => handleTabChange('escalations')}
                >
                  Unanswered Question Escalations
                </button>
              )}
            </div>

            <div className="filters-grid routing-filters-grid">
              <div className="filter-field filter-field--wide">
                <label htmlFor="routing-search" className="filter-label">
                  Search
                </label>
                <input
                  id="routing-search"
                  type="search"
                  className="filter-input"
                  value={filters.search}
                  placeholder="Reference ID, email, description, question..."
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, page: 1, search: e.target.value }))
                  }
                />
              </div>

              <div className="filter-field">
                <label htmlFor="routing-status" className="filter-label">
                  Status
                </label>
                <select
                  id="routing-status"
                  className="filter-input"
                  value={filters.status}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, page: 1, status: e.target.value }))
                  }
                >
                  <option value="">All Statuses</option>
                  {activeTab === 'requests' ? (
                    <>
                      <option value="UNASSIGNED">UNASSIGNED</option>
                      <option value="PENDING_REVIEW">PENDING_REVIEW</option>
                      <option value="ASSIGNED">ASSIGNED</option>
                      <option value="IN_PROGRESS">IN_PROGRESS</option>
                      <option value="AWAITING_ATTENDEE">AWAITING_ATTENDEE</option>
                      <option value="RESOLVED">RESOLVED</option>
                      <option value="APPROVED">APPROVED</option>
                      <option value="CLOSED">CLOSED</option>
                    </>
                  ) : (
                    <>
                      <option value="PENDING_ASSIGNMENT">PENDING_ASSIGNMENT</option>
                      <option value="ASSIGNED">ASSIGNED</option>
                      <option value="IN_PROGRESS">IN_PROGRESS</option>
                      <option value="AWAITING_CLARIFICATION">AWAITING_CLARIFICATION</option>
                      <option value="ANSWERED">ANSWERED</option>
                      <option value="RESOLVED">RESOLVED</option>
                      <option value="CLOSED">CLOSED</option>
                    </>
                  )}
                </select>
              </div>

              {activeTab === 'requests' && (
                <div className="filter-field">
                  <label htmlFor="routing-type" className="filter-label">
                    Request Type
                  </label>
                  <select
                    id="routing-type"
                    className="filter-input"
                    value={filters.requestType}
                    onChange={(e) =>
                      setFilters((prev) => ({ ...prev, page: 1, requestType: e.target.value }))
                    }
                  >
                    <option value="">All Types</option>
                    <option value="ACCESSIBILITY">ACCESSIBILITY</option>
                    <option value="MOBILITY">MOBILITY</option>
                    <option value="VISUAL_HEARING">VISUAL_HEARING</option>
                    <option value="LANGUAGE">LANGUAGE</option>
                    <option value="DIETARY">DIETARY</option>
                    <option value="OTHER">OTHER</option>
                  </select>
                </div>
              )}

              <div className="filter-field">
                <label htmlFor="routing-assigned" className="filter-label">
                  Assignment
                </label>
                <select
                  id="routing-assigned"
                  className="filter-input"
                  value={filters.assigned}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, page: 1, assigned: e.target.value }))
                  }
                >
                  <option value="">All Staff</option>
                  <option value="unassigned">Unassigned Only</option>
                  {staffList.map((staff) => (
                    <option key={staff.id} value={staff.id}>
                      {staff.full_name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {error && (
              <div className="alert-banner alert-banner--danger" role="alert">
                <p className="alert-message">{error}</p>
              </div>
            )}

            {loading ? (
              <div className="admin-state-box" role="status">
                <p>Loading queue records...</p>
              </div>
            ) : activeRows.length === 0 ? (
              <div className="admin-state-box">
                <p>No matching records found for the current filters.</p>
              </div>
            ) : (
              <div className="admin-table-wrapper" tabIndex={0}>
                <table className="admin-table">
                  <thead>
                    <tr>
                      <th scope="col">Reference</th>
                      <th scope="col">Event &amp; Source</th>
                      <th scope="col">
                        {activeTab === 'escalations' ? 'Question & Category' : 'Type & Summary'}
                      </th>
                      <th scope="col">
                        {activeTab === 'escalations' ? 'Reason' : 'Priority'}
                      </th>
                      <th scope="col">Assigned To</th>
                      <th scope="col">Status</th>
                      <th scope="col">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeRows.map((row) => (
                      <tr key={row.id}>
                        <td>
                          <strong>
                            {activeTab === 'escalations'
                              ? row.escalation_reference
                              : row.request_reference}
                          </strong>
                          <div className="table-subtext">{formatShortDate(row.created_at)}</div>
                        </td>
                        <td>
                          <div>{row.event_title}</div>
                          <div className="table-subtext">
                            {row.attendee_name || row.requester_email || row.source_channel || row.session_id}
                          </div>
                        </td>
                        <td>
                          <div className="table-tag">
                            {activeTab === 'escalations' ? row.question_category : row.request_type}
                          </div>
                          <div className="table-truncate">
                            {activeTab === 'escalations' ? row.user_question : row.description}
                          </div>
                        </td>
                        <td>
                          {activeTab === 'escalations' ? (
                            <span className="table-subtext">{row.escalation_reason}</span>
                          ) : (
                            <span
                              className={`status-badge status-badge--${getPriorityTone(row.priority)}`}
                            >
                              {row.priority}
                            </span>
                          )}
                        </td>
                        <td>{row.assigned_staff_name || 'Unassigned'}</td>
                        <td>
                          <span className="status-badge status-badge--info">{row.status}</span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() =>
                              openDetailModal(
                                activeTab === 'escalations' ? 'escalation' : 'request',
                                row.id
                              )
                            }
                          >
                            Manage
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <Pagination
              page={activePagination.page || 1}
              totalPages={activePagination.total_pages || 1}
              totalItems={activePagination.total_items || 0}
              onPageChange={(nextPage) => setFilters((prev) => ({ ...prev, page: nextPage }))}
            />
          </section>
        </main>
      </div>

      <RequestDetailModal
        open={detailOpen}
        mode={detailMode}
        detail={detailPayload}
        staffList={staffList}
        canAssign={isCoordinatorOrAdmin}
        loading={detailLoading}
        error={detailError}
        actionError={actionError}
        submitting={submittingAction}
        onClose={() => setDetailOpen(false)}
        onAssign={handleAssign}
        onStatusUpdate={handleStatusUpdate}
        onAddNote={handleAddNote}
      />
    </div>
  );
}
