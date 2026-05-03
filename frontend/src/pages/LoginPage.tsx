import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { login } from "../api";
import { useAuth } from "../context/AuthContext";

export default function LoginPage() {
  const navigate = useNavigate();
  const { setToken } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErr(null);
    setBusy(true);
    try {
      const { access_token: t } = await login(username, password);
      setToken(t);
      navigate("/chat", { replace: true });
    } catch {
      setErr("Invalid credentials");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-shell">
      <div className="auth-card skew-border">
        <div className="brand-row">
          <div className="logo-dot" aria-hidden />
          <div>
            <h1 className="h1">{`Secure Know AI`}</h1>
            <p className="muted small">Knowledge management powered by retrieval + LLMs</p>
          </div>
        </div>
        <form onSubmit={onSubmit} className="stack">
          <label className="field">
            <span>Username</span>
            <input
              className="input"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
            />
          </label>
          <label className="field">
            <span>Password</span>
            <input
              type="password"
              className="input"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
            />
          </label>
          {err && <div className="pill error">{err}</div>}
          <button type="submit" className="btn primary" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
          <div className="muted small centered">
            <Link to="/bootstrap">{`First-time setup · create admin account`}</Link>
          </div>
        </form>
      </div>
    </div>
  );
}
