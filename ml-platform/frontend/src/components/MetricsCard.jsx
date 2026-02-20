/**
 * MetricsCard.jsx
 * Muestra las métricas del último run del modelo.
 *
 * Props:
 *   metrics {object} - { accuracy, f1_score, ...otras }
 *   runId   {string} - ID del run
 */

function MetricBar({ label, value, threshold }) {
  const percentage = Math.min(Math.round(value * 100), 100);
  const passes = threshold ? value >= threshold : true;

  return (
    <div className="metric-bar-container">
      <div className="metric-bar-header">
        <span className="metric-label">{label}</span>
        <div className="metric-values">
          {threshold && (
            <span className="metric-threshold">umbral: {(threshold * 100).toFixed(0)}%</span>
          )}
          <span className={`metric-value ${passes ? "metric-pass" : "metric-fail"}`}>
            {(value * 100).toFixed(1)}%
          </span>
        </div>
      </div>
      <div className="metric-bar-track">
        <div
          className={`metric-bar-fill ${passes ? "fill-pass" : "fill-fail"}`}
          style={{ width: `${percentage}%` }}
        />
        {threshold && (
          <div
            className="metric-threshold-marker"
            style={{ left: `${threshold * 100}%` }}
            title={`Umbral: ${(threshold * 100).toFixed(0)}%`}
          />
        )}
      </div>
    </div>
  );
}

export default function MetricsCard({ metrics, runId }) {
  if (!metrics || Object.keys(metrics).length === 0) {
    return (
      <div className="card metrics-card">
        <h3>Métricas del Modelo</h3>
        <p className="empty-state">Las métricas aparecerán aquí una vez que el pipeline complete la evaluación.</p>
      </div>
    );
  }

  const { accuracy, f1_score, ...rest } = metrics;

  return (
    <div className="card metrics-card">
      <div className="card-header">
        <h3>Métricas del Modelo</h3>
        {runId && <span className="run-id-badge">Run: {runId.slice(0, 8)}…</span>}
      </div>

      <div className="metrics-list">
        {accuracy !== undefined && (
          <MetricBar label="Accuracy" value={accuracy} />
        )}
        {f1_score !== undefined && (
          <MetricBar label="F1 Score" value={f1_score} />
        )}
        {/* Métricas adicionales */}
        {Object.entries(rest).map(([key, val]) =>
          typeof val === "number" ? (
            <MetricBar key={key} label={key} value={val} />
          ) : null
        )}
      </div>
    </div>
  );
}
