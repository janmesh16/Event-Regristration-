import { DEMO_SCENARIOS } from '../services/registrationMockAdapter';
import { areDemoControlsEnabled } from '../services/registrationService';

export function Header({ demoScenario, onDemoScenarioChange, onNavigate }) {
  const showControls = areDemoControlsEnabled();
  const isDemoActive = demoScenario && demoScenario !== DEMO_SCENARIOS.LIVE;

  return (
    <header className="site-header">
      <div className="container header-inner">
        <div className="brand-group">
          <div className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M8 2v4M16 2v4M3 10h18M5 6h14a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z" />
              <path d="m9 15 2 2 4-4" />
            </svg>
          </div>
          <div>
            <p className="brand-title">EventFlow Assistant</p>
            <p className="brand-subtitle">AI-Powered Event Registration &middot; Case Study No. 167</p>
          </div>
        </div>

        <div className="header-actions">
          {isDemoActive && (
            <span className="demo-badge" role="status">
              DEMO MODE (Simulated)
            </span>
          )}

          {showControls && (
            <div className="demo-selector">
              <label htmlFor="demo-mode-select" className="demo-selector-label">
                API Mode
              </label>
              <select
                id="demo-mode-select"
                className="demo-select"
                value={demoScenario}
                onChange={(e) => onDemoScenarioChange(e.target.value)}
              >
                <option value={DEMO_SCENARIOS.LIVE}>Live Flask API</option>
                <option value={DEMO_SCENARIOS.SUCCESS}>DEMO: Simulate Success (201)</option>
                <option value={DEMO_SCENARIOS.DUPLICATE}>DEMO: Duplicate Email (409)</option>
                <option value={DEMO_SCENARIOS.CAPACITY_FULL}>DEMO: Capacity Full (409)</option>
                <option value={DEMO_SCENARIOS.VALIDATION_ERROR}>DEMO: Validation Error (400)</option>
                <option value={DEMO_SCENARIOS.NETWORK_ERROR}>DEMO: Connection Failure</option>
              </select>
            </div>
          )}

          <a
            href="/admin/login"
            className="header-admin-link"
            onClick={(e) => {
              if (onNavigate) {
                e.preventDefault();
                onNavigate('/admin/login');
              }
            }}
          >
            Organizer Login
          </a>
        </div>
      </div>
    </header>
  );
}
