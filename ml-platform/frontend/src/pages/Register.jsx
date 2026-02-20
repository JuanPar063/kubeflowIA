/**
 * Register.jsx
 * Página de registro de nuevo usuario.
 * Llama a POST /auth/register con email, password y GitHub URL.
 */

import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export default function Register() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    email: "",
    password: "",
    github_url: "",
  });
  const [error, setError] = useState("");
  const [warnings, setWarnings] = useState("");
  const [loading, setLoading] = useState(false);

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
    setError("");
    setWarnings("");
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setWarnings("");

    try {
      const res = await fetch(`${API_URL}/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || "Error al registrarse");
      }

      // Guardar credenciales y redirigir
      localStorage.setItem("api_key", data.api_key);
      localStorage.setItem("user_id", data.user_id);

      if (data.message && data.message.includes("ADVERTENCIAS")) {
        setWarnings(data.message);
        // Dar tiempo para leer el warning antes de redirigir
        setTimeout(() => navigate("/dashboard"), 3000);
      } else {
        navigate("/dashboard");
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-logo">
          <span className="logo-icon">⚡</span>
          <h1>ML Platform</h1>
          <p className="auth-subtitle">Crea tu cuenta y despliega tu primer modelo</p>
        </div>

        <form onSubmit={handleSubmit} className="auth-form">
          <h2>Crear cuenta</h2>

          {error && <div className="alert alert-error">{error}</div>}
          {warnings && <div className="alert alert-warning">{warnings}</div>}

          <div className="form-group">
            <label htmlFor="email">Email</label>
            <input
              id="email"
              name="email"
              type="email"
              value={form.email}
              onChange={handleChange}
              placeholder="tu@email.com"
              required
              autoComplete="email"
            />
          </div>

          <div className="form-group">
            <label htmlFor="password">Contraseña</label>
            <input
              id="password"
              name="password"
              type="password"
              value={form.password}
              onChange={handleChange}
              placeholder="Mínimo 8 caracteres"
              required
              autoComplete="new-password"
              minLength={8}
            />
          </div>

          <div className="form-group">
            <label htmlFor="github_url">URL de tu repositorio GitHub</label>
            <input
              id="github_url"
              name="github_url"
              type="url"
              value={form.github_url}
              onChange={handleChange}
              placeholder="https://github.com/usuario/mi-modelo"
              required
            />
            <span className="form-hint">
              El repo debe contener <code>notebook.ipynb</code> y <code>mlops.yaml</code>
            </span>
          </div>

          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? "Configurando tu pipeline..." : "Crear cuenta y conectar GitHub"}
          </button>

          <p className="auth-link">
            ¿Ya tienes cuenta?{" "}
            <Link to="/login">Inicia sesión</Link>
          </p>
        </form>
      </div>
    </div>
  );
}
