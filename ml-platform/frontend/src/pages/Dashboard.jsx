/**
 * Dashboard.jsx
 * Panel principal del usuario. Se conecta al WebSocket y actualiza
 * en tiempo real sin que el usuario recargue la página.
 *
 * Muestra:
 *   - PipelineProgress: progreso del pipeline actual
 *   - MetricsCard:      métricas del último run
 *   - EndpointCard:     URL del endpoint + API Key
 *   - RunHistory:       tabla de los últimos runs
 */

import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import EndpointCard from "../components/EndpointCard";
import MetricsCard from "../components/MetricsCard";
import PipelineProgress from "../components/PipelineProgress";

const API_URL    = import.meta.env.VITE_API_URL    || "http://localhost:8000";
const WS_URL     = import.meta.env.VITE_WS_URL     || "ws://localhost:8000";

// ── Tabla de historial de runs ─────────────────────────────────────────────────
function RunHistory({ runs }) {
  if (!runs || runs.length === 0) {
    return (
      <div className="card run-history">
        <h3>Historial de Ejecuciones</h3>
        <p className="empty-state">Aún no hay ejecuciones. Haz push a tu repositorio para comenzar.</p>
      </div>
    );
  }

  return (
    <div className="card run-history">
      <h3>Historial de Ejecuciones</h3>
      <div className="table-wrapper">
        <table>
          <thead>
            <tr>
              <th>Run ID</th>
              <th>Estado</th>
              <th>Accuracy</th>
              <th>F1 Score</th>
              <th>Iniciado</th>
              <th>Completado</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((run) => (
              <tr key={run.id}>
                <td>
                  <code>{run.id.slice(0, 8)}…</code>
                </td>
                <td>
                  <span className={`badge badge-${run.status}`}>{run.status}</span>
                </td>
                <td>{run.accuracy != null ? `${(run.accuracy * 100).toFixed(1)}%` : "—"}</td>
                <td>{run.f1_score != null ? `${(run.f1_score * 100).toFixed(1)}%` : "—"}</td>
                <td>{run.started_at ? new Date(run.started_at).toLocaleString() : "—"}</td>
                <td>{run.finished_at ? new Date(run.finished_at).toLocaleString() : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ── Dashboard principal ────────────────────────────────────────────────────────
export default function Dashboard() {
  const navigate = useNavigate();
  const wsRef    = useRef(null);

  const userId  = localStorage.getItem("user_id");
  const token   = localStorage.getItem("token");
  const apiKey  = localStorage.getItem("api_key");

  // Estado del pipeline
  const [pipelineStatus, setPipelineStatus] = useState("pending");
  const [currentStage,   setCurrentStage]   = useState(null);
  const [metrics,        setMetrics]         = useState({});
  const [endpoint,       setEndpoint]        = useState(null);
  const [runs,           setRuns]            = useState([]);
  const [projects,       setProjects]        = useState([]);
  const [wsConnected,    setWsConnected]     = useState(false);
  const [error,          setError]           = useState("");

  // ── Autenticación ───────────────────────────────────────────────────────────
  useEffect(() => {
    if (!userId || !token) {
      navigate("/login");
    }
  }, [userId, token, navigate]);

  // ── Cargar datos iniciales ──────────────────────────────────────────────────
  useEffect(() => {
    if (!userId || !token) return;

    const headers = { Authorization: `Bearer ${token}` };

    // Cargar proyectos del usuario
    fetch(`${API_URL}/projects`, { headers })
      .then((r) => r.json())
      .then((data) => {
        if (Array.isArray(data)) {
          setProjects(data);
          if (data.length > 0) {
            const proj = data[0];
            setPipelineStatus(proj.status || "pending");
            setEndpoint(proj.endpoint || null);
          }
        }
      })
      .catch((e) => setError(`Error cargando proyectos: ${e.message}`));

    // Cargar runs del primer proyecto
    fetch(`${API_URL}/projects`, { headers })
      .then((r) => r.json())
      .then(async (projs) => {
        if (Array.isArray(projs) && projs.length > 0) {
          const runsRes = await fetch(`${API_URL}/projects/${projs[0].id}/runs`, { headers });
          const runsData = await runsRes.json();
          if (Array.isArray(runsData)) {
            setRuns(runsData);
            // Poblar métricas con el último run exitoso
            const lastSuccess = runsData.find((r) => r.status === "success");
            if (lastSuccess) {
              setMetrics({
                accuracy: lastSuccess.accuracy,
                f1_score: lastSuccess.f1_score,
              });
            }
          }
        }
      })
      .catch(() => {});
  }, [userId, token]);

  // ── WebSocket ───────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!userId) return;

    const wsEndpoint = `${WS_URL}/ws/${userId}`;
    const ws = new WebSocket(wsEndpoint);
    wsRef.current = ws;

    ws.onopen = () => {
      setWsConnected(true);
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.event === "pipeline_update") {
          if (msg.status)   setPipelineStatus(msg.status);
          if (msg.stage)    setCurrentStage(msg.stage);
          if (msg.metrics)  setMetrics(msg.metrics);
          if (msg.endpoint) setEndpoint(msg.endpoint);

          // Actualizar historial de runs (agregar run si es nuevo)
          if (msg.run_id) {
            setRuns((prev) => {
              const exists = prev.find((r) => r.id === msg.run_id);
              if (!exists) {
                return [
                  {
                    id:          msg.run_id,
                    status:      msg.status,
                    accuracy:    msg.metrics?.accuracy,
                    f1_score:    msg.metrics?.f1_score,
                    started_at:  new Date().toISOString(),
                    finished_at: msg.status !== "running" ? new Date().toISOString() : null,
                  },
                  ...prev,
                ];
              }
              return prev.map((r) =>
                r.id === msg.run_id
                  ? {
                      ...r,
                      status:      msg.status,
                      accuracy:    msg.metrics?.accuracy ?? r.accuracy,
                      f1_score:    msg.metrics?.f1_score  ?? r.f1_score,
                      finished_at: msg.status !== "running" ? new Date().toISOString() : r.finished_at,
                    }
                  : r
              );
            });
          }
        }
      } catch {
        // Ignorar mensajes mal formados
      }
    };

    ws.onclose = () => setWsConnected(false);
    ws.onerror = () => setWsConnected(false);

    return () => ws.close();
  }, [userId]);

  const handleLogout = () => {
    localStorage.clear();
    navigate("/login");
  };

  // ── Render ──────────────────────────────────────────────────────────────────
  return (
    <div className="dashboard">
      {/* Header */}
      <header className="dashboard-header">
        <div className="header-brand">
          <span className="logo-icon">⚡</span>
          <span className="header-title">ML Platform</span>
        </div>
        <div className="header-right">
          <span
            className={`ws-indicator ${wsConnected ? "ws-connected" : "ws-disconnected"}`}
            title={wsConnected ? "Tiempo real activo" : "Sin conexión en tiempo real"}
          >
            {wsConnected ? "● En vivo" : "○ Desconectado"}
          </span>
          <button className="btn btn-outline" onClick={handleLogout}>
            Salir
          </button>
        </div>
      </header>

      <main className="dashboard-main">
        {error && <div className="alert alert-error">{error}</div>}

        {/* Pipeline Progress */}
        <PipelineProgress
          currentStage={currentStage}
          status={pipelineStatus}
        />

        {/* Métricas y Endpoint en grid */}
        <div className="cards-grid">
          <MetricsCard metrics={metrics} runId={runs[0]?.id} />
          <EndpointCard endpoint={endpoint} apiKey={apiKey} />
        </div>

        {/* Historial de runs */}
        <RunHistory runs={runs} />

        {/* Instrucciones si no hay proyectos */}
        {projects.length === 0 && (
          <div className="card onboarding-card">
            <h3>Cómo usar la plataforma</h3>
            <ol>
              <li>Sube <code>notebook.ipynb</code> con los tags correctos a tu repositorio GitHub.</li>
              <li>Sube <code>mlops.yaml</code> con la configuración de tu pipeline.</li>
              <li>Haz push y la plataforma detectará el cambio automáticamente.</li>
              <li>El pipeline se ejecutará y tu modelo quedará desplegado en minutos.</li>
            </ol>
            <p>
              Consulta la documentación para ver el formato exacto de los tags y el mlops.yaml.
            </p>
          </div>
        )}
      </main>
    </div>
  );
}
