/**
 * PipelineProgress.jsx
 * Visualización del progreso del pipeline con los 6 stages.
 * Se actualiza en tiempo real vía WebSocket.
 *
 * Props:
 *   currentStage {string}  - stage actualmente en ejecución
 *   status       {string}  - "pending" | "running" | "success" | "failed"
 */

const STAGES = [
  { id: "preprocess",  label: "Preprocesado",  icon: "🔧" },
  { id: "process",     label: "Procesado",      icon: "⚙️" },
  { id: "train",       label: "Entrenamiento",  icon: "🧠" },
  { id: "evaluate",    label: "Evaluación",     icon: "📊" },
  { id: "save-model",  label: "Modelo",         icon: "💾" },
  { id: "deploy",      label: "Despliegue",     icon: "🚀" },
];

function getStageStatus(stageId, currentStage, pipelineStatus) {
  const stageIndex   = STAGES.findIndex((s) => s.id === stageId);
  const currentIndex = STAGES.findIndex((s) => s.id === currentStage);

  if (pipelineStatus === "pending") return "pending";

  if (pipelineStatus === "failed" && stageIndex === currentIndex) return "failed";
  if (stageIndex < currentIndex) return "success";
  if (stageIndex === currentIndex) {
    return pipelineStatus === "success" ? "success" : "running";
  }
  return "pending";
}

const STATUS_CONFIG = {
  pending: { className: "stage-pending",  icon: "○", label: "Pendiente" },
  running: { className: "stage-running",  icon: "◌", label: "Ejecutando" },
  success: { className: "stage-success",  icon: "✓", label: "Completado" },
  failed:  { className: "stage-failed",   icon: "✗", label: "Fallido"   },
};

export default function PipelineProgress({ currentStage, status }) {
  return (
    <div className="pipeline-progress">
      <div className="pipeline-header">
        <h3>Estado del Pipeline</h3>
        <span className={`pipeline-badge badge-${status}`}>
          {status === "running"  && "En ejecución"}
          {status === "success"  && "Completado"}
          {status === "failed"   && "Fallido"}
          {status === "pending"  && "Esperando push"}
        </span>
      </div>

      <div className="stages-track">
        {STAGES.map((stage, idx) => {
          const stageStatus = getStageStatus(stage.id, currentStage, status);
          const config = STATUS_CONFIG[stageStatus];

          return (
            <div key={stage.id} className={`stage-item ${config.className}`}>
              {/* Conector entre stages */}
              {idx > 0 && (
                <div className={`stage-connector ${stageStatus === "pending" ? "" : "connector-active"}`} />
              )}

              <div className="stage-circle" title={config.label}>
                {stageStatus === "running" ? (
                  <span className="spinner-icon">⟳</span>
                ) : (
                  <span>{config.icon}</span>
                )}
              </div>

              <div className="stage-info">
                <span className="stage-emoji">{stage.icon}</span>
                <span className="stage-label">{stage.label}</span>
              </div>
            </div>
          );
        })}
      </div>

      {status === "failed" && currentStage && (
        <div className="pipeline-error-hint">
          Fallo en el stage <strong>{currentStage}</strong>. Revisa los logs en Argo UI.
        </div>
      )}
    </div>
  );
}
