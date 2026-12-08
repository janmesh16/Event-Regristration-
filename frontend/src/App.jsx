import { useCallback, useEffect, useState } from 'react';
import { useAdminAuth } from './hooks/useAdminAuth';
import { RegistrationPage } from './pages/RegistrationPage';
import { AdminDashboardPage } from './pages/admin/AdminDashboardPage';
import { AdminFaqsPage } from './pages/admin/AdminFaqsPage';
import { AdminLoginPage } from './pages/admin/AdminLoginPage';
import { AdminNotificationsPage } from './pages/admin/AdminNotificationsPage';
import { AttendeeManagementPage } from './pages/admin/AttendeeManagementPage';
import { RequestsEscalationsPage } from './pages/admin/RequestsEscalationsPage';

function normalizePath(rawPath) {
  if (!rawPath || rawPath === '/') return '/';
  return rawPath.replace(/\/+$/, '') || '/';
}

export default function App() {
  const [currentPath, setCurrentPath] = useState(() =>
    normalizePath(window.location.pathname)
  );
  const isAdminRoute = currentPath.startsWith('/admin');

  const {
    admin,
    isAuthenticated,
    checkingSession,
    submittingLogin,
    authError,
    setAuthError,
    login,
    logout,
    handleUnauthorized,
  } = useAdminAuth({ autoCheck: isAdminRoute });

  const navigate = useCallback((nextPath) => {
    const normalized = normalizePath(nextPath);
    if (window.location.pathname !== normalized) {
      window.history.pushState({}, '', normalized);
    }
    setCurrentPath(normalized);
  }, []);

  useEffect(() => {
    const onPopState = () => setCurrentPath(normalizePath(window.location.pathname));
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  const handleLogout = useCallback(async () => {
    await logout();
    navigate('/admin/login');
  }, [logout, navigate]);

  const handleSessionExpired = useCallback(() => {
    handleUnauthorized();
    navigate('/admin/login');
  }, [handleUnauthorized, navigate]);

  if (!isAdminRoute) {
    return <RegistrationPage onNavigate={navigate} />;
  }

  if (checkingSession) {
    return (
      <main className="admin-login-shell">
        <div className="admin-state-box" role="status">
          <p>Verifying administrator session...</p>
        </div>
      </main>
    );
  }

  if (currentPath === '/admin/login' || currentPath === '/admin') {
    if (isAuthenticated) {
      return (
        <AdminDashboardPage
          admin={admin}
          currentPath="/admin/dashboard"
          onNavigate={navigate}
          onLogout={handleLogout}
          onUnauthorized={handleSessionExpired}
        />
      );
    }
    return (
      <AdminLoginPage
        onLogin={login}
        submitting={submittingLogin}
        authError={authError}
        onClearError={() => setAuthError('')}
        onNavigate={navigate}
      />
    );
  }

  if (!isAuthenticated) {
    return (
      <AdminLoginPage
        onLogin={login}
        submitting={submittingLogin}
        authError={authError}
        onClearError={() => setAuthError('')}
        onNavigate={navigate}
      />
    );
  }

  if (currentPath === '/admin/attendees') {
    return (
      <AttendeeManagementPage
        admin={admin}
        currentPath={currentPath}
        onNavigate={navigate}
        onLogout={handleLogout}
        onUnauthorized={handleSessionExpired}
      />
    );
  }

  if (currentPath === '/admin/requests') {
    return (
      <RequestsEscalationsPage
        admin={admin}
        currentPath={currentPath}
        onNavigate={navigate}
        onLogout={handleLogout}
        onUnauthorized={handleSessionExpired}
      />
    );
  }

  if (currentPath === '/admin/notifications') {
    return (
      <AdminNotificationsPage
        admin={admin}
        currentPath={currentPath}
        onNavigate={navigate}
        onLogout={handleLogout}
        onUnauthorized={handleSessionExpired}
      />
    );
  }

  if (currentPath === '/admin/faqs') {
    return (
      <AdminFaqsPage
        admin={admin}
        currentPath={currentPath}
        onNavigate={navigate}
        onLogout={handleLogout}
        onUnauthorized={handleSessionExpired}
      />
    );
  }

  return (
    <AdminDashboardPage
      admin={admin}
      currentPath="/admin/dashboard"
      onNavigate={navigate}
      onLogout={handleLogout}
      onUnauthorized={handleSessionExpired}
    />
  );
}
