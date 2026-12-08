export function AdminSidebar({ currentPath, onNavigate, mobileOpen, onCloseMobile }) {
  const navItems = [
    { path: '/admin/dashboard', label: 'Dashboard Overview' },
    { path: '/admin/attendees', label: 'Attendee Management' },
    { path: '/admin/requests', label: 'Requests & Escalations' },
    { path: '/admin/notifications', label: 'Notifications' },
    { path: '/admin/faqs', label: 'FAQ Knowledge Base' },
  ];

  const handleLinkClick = (e, path) => {
    e.preventDefault();
    onNavigate(path);
    onCloseMobile?.();
  };

  return (
    <aside
      id="admin-sidebar-nav"
      className={`admin-sidebar ${mobileOpen ? 'admin-sidebar--open' : ''}`}
      aria-label="Administrator sidebar"
    >
      <div className="admin-sidebar-brand">
        <div className="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M8 2v4M16 2v4M3 10h18M5 6h14a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z" />
            <path d="m9 15 2 2 4-4" />
          </svg>
        </div>
        <div>
          <p className="admin-brand-name">EventFlow Admin</p>
          <p className="admin-brand-sub">Organizer Portal</p>
        </div>
      </div>

      <nav aria-label="Admin navigation" className="admin-nav">
        <ul className="admin-nav-list">
          {navItems.map((item) => {
            const isCurrent = currentPath === item.path;
            return (
              <li key={item.path}>
                <a
                  href={item.path}
                  className={`admin-nav-link ${isCurrent ? 'admin-nav-link--active' : ''}`}
                  aria-current={isCurrent ? 'page' : undefined}
                  onClick={(e) => handleLinkClick(e, item.path)}
                >
                  {item.label}
                </a>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="admin-sidebar-footer">
        <a
          href="/"
          className="admin-public-link"
          onClick={(e) => handleLinkClick(e, '/')}
        >
          View Public Registration Page
        </a>
      </div>
    </aside>
  );
}
