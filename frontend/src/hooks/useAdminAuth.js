import { useCallback, useEffect, useState } from 'react';
import {
  clearCsrfToken,
  fetchCurrentAdmin,
  loginAdmin,
  logoutAdmin,
} from '../services/adminService';

export function useAdminAuth({ autoCheck = true } = {}) {
  const [admin, setAdmin] = useState(null);
  const [checkingSession, setCheckingSession] = useState(autoCheck);
  const [submittingLogin, setSubmittingLogin] = useState(false);
  const [authError, setAuthError] = useState('');

  const refreshSession = useCallback(async () => {
    setCheckingSession(true);
    const res = await fetchCurrentAdmin();
    if (res.ok && res.data?.admin) {
      setAdmin(res.data.admin);
      setAuthError('');
    } else {
      setAdmin(null);
    }
    setCheckingSession(false);
    return res;
  }, []);

  useEffect(() => {
    if (!autoCheck) {
      setCheckingSession(false);
      return;
    }
    refreshSession();
  }, [autoCheck, refreshSession]);

  const login = useCallback(async ({ email, password }) => {
    setSubmittingLogin(true);
    setAuthError('');
    try {
      const res = await loginAdmin({ email, password });
      if (res.ok && res.data?.admin) {
        setAdmin(res.data.admin);
        return { ok: true, admin: res.data.admin };
      }
      setAuthError(res.message || 'Invalid administrator email or password.');
      return { ok: false, message: res.message, fields: res.fields };
    } finally {
      setSubmittingLogin(false);
    }
  }, []);

  const logout = useCallback(async () => {
    await logoutAdmin();
    clearCsrfToken();
    setAdmin(null);
    setAuthError('');
  }, []);

  const handleUnauthorized = useCallback(() => {
    clearCsrfToken();
    setAdmin(null);
  }, []);

  return {
    admin,
    isAuthenticated: Boolean(admin),
    checkingSession,
    submittingLogin,
    authError,
    setAuthError,
    login,
    logout,
    refreshSession,
    handleUnauthorized,
  };
}
