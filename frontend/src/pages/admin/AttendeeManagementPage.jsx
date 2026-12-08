import { useEffect, useState } from 'react';
import { AdminHeader } from '../../components/admin/AdminHeader';
import { AdminSidebar } from '../../components/admin/AdminSidebar';
import { AttendeeDetails } from '../../components/admin/AttendeeDetails';
import { AttendeeFilters } from '../../components/admin/AttendeeFilters';
import { AttendeeTable } from '../../components/admin/AttendeeTable';
import { Pagination } from '../../components/admin/Pagination';
import { useAttendees } from '../../hooks/useAttendees';

export function AttendeeManagementPage({
  admin,
  currentPath,
  onNavigate,
  onLogout,
  onUnauthorized,
}) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const {
    filters,
    page,
    items,
    pagination,
    eventOptions,
    loading,
    error,
    selectedAttendee,
    detailOpen,
    detailLoading,
    detailError,
    setPage,
    updateFilterField,
    applyFilters,
    resetFilters,
    reload,
    openAttendeeDetail,
    closeAttendeeDetail,
  } = useAttendees({ enabled: Boolean(admin), onUnauthorized });

  useEffect(() => {
    document.title = 'Attendee Management | EventFlow Admin';
  }, []);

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
          title="Attendee Management"
          admin={admin}
          onLogout={onLogout}
          mobileNavOpen={mobileNavOpen}
          onToggleMobileNav={() => setMobileNavOpen((prev) => !prev)}
        />

        <main className="admin-content">
          <AttendeeFilters
            filters={filters}
            eventOptions={eventOptions}
            loading={loading}
            onFilterChange={updateFilterField}
            onApply={() => applyFilters()}
            onReset={resetFilters}
          />

          <AttendeeTable
            items={items}
            loading={loading}
            error={error}
            onSelectAttendee={openAttendeeDetail}
            onRetry={reload}
          />

          <Pagination
            page={page}
            limit={pagination.limit || 20}
            totalItems={pagination.total_items || 0}
            totalPages={pagination.total_pages || 0}
            loading={loading}
            onPageChange={setPage}
          />

          <AttendeeDetails
            open={detailOpen}
            attendee={selectedAttendee}
            loading={detailLoading}
            error={detailError}
            onClose={closeAttendeeDetail}
          />
        </main>
      </div>
    </div>
  );
}
