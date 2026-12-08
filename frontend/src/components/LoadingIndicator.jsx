export function LoadingIndicator({ label = 'Submitting registration...' }) {
  return (
    <span className="loading-indicator" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
