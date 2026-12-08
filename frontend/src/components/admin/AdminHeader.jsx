export function AdminHeader({
  title,
  admin,
  onLogout,
  mobileNavOpen,
  onToggleMobileNav,
}) {
  return (
    <header className="admin-header">
      <div className="admin-header-left">
        <button
          type="button"
          className="btn btn-secondary btn-sm admin-menu-toggle"
          aria-expanded={mobileNavOpen}
          aria-controls="admin-sidebar-nav"
          onClick={onToggleMobileNav}
        >
          {mobileNavOpen ? 'Close Menu' : 'Menu'}
        </button>
        <h1 className="admin-page-title">{title}</h1>
      </div>

      <div className="admin-header-right">
        {admin && (
          <div className="admin-account-chip">
            <span className="admin-account-name">{admin.full_name}</span>
            <span className="admin-role-badge">{admin.role}</span>
          </div>
        )}
        <button type="button" className="btn btn-secondary btn-sm" onClick={onLogout}>
          Sign Out
        </button>
      </div>
    </header>
  );
}
