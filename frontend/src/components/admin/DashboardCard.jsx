export function DashboardCard({ title, value, subtitle, tone = 'neutral' }) {
  return (
    <article className={`kpi-card kpi-card--${tone}`}>
      <p className="kpi-title">{title}</p>
      <p className="kpi-value">{value}</p>
      {subtitle && <p className="kpi-subtitle">{subtitle}</p>}
    </article>
  );
}
