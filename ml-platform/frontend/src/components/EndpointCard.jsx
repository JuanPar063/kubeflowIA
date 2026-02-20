/**
 * EndpointCard.jsx
 * Muestra el endpoint REST del modelo desplegado con:
 *   - URL del endpoint (con botón copiar)
 *   - API Key del usuario (con botón copiar)
 *   - Ejemplo de uso con curl
 *
 * Props:
 *   endpoint {string} - URL del endpoint (ej: https://api.tuplataforma.com/predict/user123)
 *   apiKey   {string} - API key del usuario
 */

import { useState } from "react";

function CopyButton({ text }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback para navegadores sin clipboard API
      const el = document.createElement("textarea");
      el.value = text;
      document.body.appendChild(el);
      el.select();
      document.execCommand("copy");
      document.body.removeChild(el);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  return (
    <button
      className={`btn-copy ${copied ? "btn-copied" : ""}`}
      onClick={handleCopy}
      title="Copiar al portapapeles"
    >
      {copied ? "✓ Copiado" : "Copiar"}
    </button>
  );
}

export default function EndpointCard({ endpoint, apiKey }) {
  if (!endpoint) {
    return (
      <div className="card endpoint-card">
        <h3>Tu Endpoint REST</h3>
        <p className="empty-state">
          El endpoint aparecerá aquí cuando el pipeline complete el despliegue.
          Haz push a tu repositorio de GitHub para comenzar.
        </p>
        <div className="endpoint-placeholder">
          <code>https://api.tuplataforma.com/predict/tu-user-id</code>
        </div>
      </div>
    );
  }

  const curlExample = `curl -X POST ${endpoint} \\
  -H "Content-Type: application/json" \\
  -H "X-API-Key: ${apiKey}" \\
  -d '{"features": [1.2, 3.4, 5.6, 7.8]}'`;

  const healthUrl = endpoint.replace("/predict", "") + "/health";

  return (
    <div className="card endpoint-card endpoint-active">
      <div className="card-header">
        <h3>Tu Endpoint REST</h3>
        <span className="badge badge-success">Activo</span>
      </div>

      {/* URL del endpoint */}
      <div className="endpoint-row">
        <label>Endpoint de Predicción</label>
        <div className="copy-row">
          <code className="endpoint-url">{endpoint}</code>
          <CopyButton text={endpoint} />
        </div>
      </div>

      {/* API Key */}
      <div className="endpoint-row">
        <label>Tu API Key</label>
        <div className="copy-row">
          <code className="api-key">{apiKey || "—"}</code>
          {apiKey && <CopyButton text={apiKey} />}
        </div>
      </div>

      {/* Health check URL */}
      <div className="endpoint-row">
        <label>Health Check</label>
        <div className="copy-row">
          <code className="endpoint-url">{healthUrl}</code>
          <a
            href={healthUrl}
            target="_blank"
            rel="noreferrer"
            className="btn-copy"
          >
            Abrir
          </a>
        </div>
      </div>

      {/* Ejemplo de uso */}
      <div className="endpoint-example">
        <label>Ejemplo de uso (curl)</label>
        <div className="code-block-wrapper">
          <pre className="code-block">{curlExample}</pre>
          <CopyButton text={curlExample} />
        </div>
      </div>

      {/* Formato de respuesta */}
      <details className="response-format">
        <summary>Formato de respuesta</summary>
        <pre className="code-block">
{`{
  "prediction": [0],
  "framework": "sklearn",
  "user_id": "..."
}`}
        </pre>
      </details>
    </div>
  );
}
