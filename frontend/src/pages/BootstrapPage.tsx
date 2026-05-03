import { type ChangeEvent, type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { bootstrap } from "../api";

export default function BootstrapPage() {
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErr(null);
    setBusy(true);
    try {
      await bootstrap(username, password);
      navigate("/login", { replace: true });
    } catch (ex: unknown) {
      const msg = ex instanceof Error ? ex.message : "Bootstrap failed";
      setErr(msg);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-shell">
      <div className="auth-card skew-border">
        <div className="brand-row">
          <div className="logo-dot warn" aria-hidden />
          <div>
            <h1 className="h1">{`Bootstrap admin`}</h1>
            <p className="muted small">{`Runs once · creates the administrator account.`}</p>
          </div>
        </div>
        <form onSubmit={onSubmit} className="stack">
          <label className="field">
            <span>Username</span>
            <input
              className="input"
              value={username}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setUsername(e.target.value)}
              required
            />
          </label>
          <label className="field">
            <span>Password (min 8)</span>
            <input
              type="password"
              className="input"
              value={password}
              onChange={(e: ChangeEvent<HTMLInputElement>) => setPassword(e.target.value)}
              minLength={8}
              required
            />
          </label>
          {err && <div className="pill error">{err}</div>}
          <button type="submit" className="btn primary" disabled={busy}>
            {busy ? `Creating…` : `Create admin`}
          </button>
          <div className="muted small centered">
            <Link to="/login">{`Back to sign in`}</Link>
          </div>
        </form>
      </div>
    </div>
  );
}
