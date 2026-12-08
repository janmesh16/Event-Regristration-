import { useEffect, useState } from 'react';
import { LoadingIndicator } from '../../components/LoadingIndicator';

export function AdminLoginPage({
  onLogin,
  submitting,
  authError,
  onClearError,
  onNavigate,
}) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [localError, setLocalError] = useState('');

  useEffect(() => {
    document.title = 'Organizer Sign In | EventFlow Admin';
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setLocalError('Enter your administrator email address.');
      return;
    }
    if (!password) {
      setLocalError('Enter your administrator password.');
      return;
    }

    setLocalError('');
    const result = await onLogin({ email: trimmedEmail, password });
    if (result.ok) {
      onNavigate('/admin/dashboard');
    }
  };

  const displayError = localError || authError;

  return (
    <main className="admin-login-shell">
      <section className="admin-login-card" aria-labelledby="admin-login-heading">
        <div className="card-header">
          <p className="step-eyebrow">Protected Organizer Portal</p>
          <h1 id="admin-login-heading" className="card-title">
            Administrator Sign In
          </h1>
          <p className="card-subtitle">
            Sign in with your authorized coordinator credentials to monitor registrations and manage
            attendees.
          </p>
        </div>

        {displayError && (
          <div className="alert-banner alert-banner--danger" role="alert">
            <div className="alert-icon" aria-hidden="true">
              !
            </div>
            <div className="alert-content">
              <p className="alert-title">Sign-in unsuccessful</p>
              <p className="alert-message">{displayError}</p>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate className="reg-form">
          <div className="form-field">
            <label htmlFor="admin-login-email" className="field-label">
              Administrator Email <span className="required-mark" aria-hidden="true">*</span>
            </label>
            <input
              id="admin-login-email"
              name="email"
              type="email"
              className="field-control"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                setLocalError('');
                onClearError?.();
              }}
              autoComplete="email"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              required
              disabled={submitting}
            />
          </div>

          <div className="form-field">
            <label htmlFor="admin-login-password" className="field-label">
              Password <span className="required-mark" aria-hidden="true">*</span>
            </label>
            <div className="password-row">
              <input
                id="admin-login-password"
                name="password"
                type={showPassword ? 'text' : 'password'}
                className="field-control"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  setLocalError('');
                  onClearError?.();
                }}
                autoComplete="current-password"
                required
                disabled={submitting}
              />
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                aria-pressed={showPassword}
                onClick={() => setShowPassword((prev) => !prev)}
              >
                {showPassword ? 'Hide' : 'Show'}
              </button>
            </div>
          </div>

          <button type="submit" className="btn btn-primary btn-full" disabled={submitting}>
            {submitting ? <LoadingIndicator label="Signing in..." /> : 'Sign In to Dashboard'}
          </button>
        </form>

        <div className="login-footer-link">
          <a
            href="/"
            onClick={(e) => {
              e.preventDefault();
              onNavigate('/');
            }}
          >
            Return to Public Event Registration
          </a>
        </div>
      </section>
    </main>
  );
}
