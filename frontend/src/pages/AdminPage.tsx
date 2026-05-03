import type { ChangeEvent, FormEvent } from "react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  adminCreateUser,
  adminDocsList,
  adminDocDelete,
  adminDocReindex,
  adminRagGet,
  adminRagPatch,
  adminSharePointSync,
  adminUpload,
  type DocRow,
  type RagConfig,
} from "../api";
import { useAuth } from "../context/AuthContext";

export default function AdminPage() {
  const { token, logout } = useAuth();
  const tk = token!;

  const [rag, setRag] = useState<RagConfig | null>(null);
  const [docs, setDocs] = useState<DocRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const [newUserName, setNewUserName] = useState("");
  const [newUserPass, setNewUserPass] = useState("");
  const [newUserRole, setNewUserRole] = useState<"user" | "admin">("user");

  const refresh = useCallback(async () => {
    const [rg, lst] = await Promise.all([adminRagGet(tk), adminDocsList(tk)]);
    setRag(rg);
    setDocs(lst);
  }, [tk]);

  useEffect(() => {
    refresh().catch((e: unknown) => setMsg(String(e)));
  }, [refresh]);

  const saveRag = async (partial: Partial<RagConfig>) => {
    setBusy(true);
    setMsg(null);
    try {
      const rg = await adminRagPatch(tk, partial);
      setRag(rg);
      setMsg("Saved.");
    } catch (e: unknown) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const onUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    setBusy(true);
    try {
      await adminUpload(tk, f);
      await refresh();
      setMsg(`Uploaded · ${f.name}`);
    } catch (ex: unknown) {
      setMsg(ex instanceof Error ? ex.message : String(ex));
    } finally {
      setBusy(false);
    }
  };

  const onSyncNow = async () => {
    setBusy(true);
    try {
      await adminSharePointSync(tk);
      await refresh();
      setMsg(`Simulated SharePoint sync complete.`);
    } catch (e: unknown) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const onCreateUser = async (ev: FormEvent) => {
    ev.preventDefault();
    setBusy(true);
    try {
      await adminCreateUser(tk, { username: newUserName, password: newUserPass, role: newUserRole });
      setMsg(`Created user ${newUserName}`);
      setNewUserName("");
      setNewUserPass("");
      setNewUserRole("user");
    } catch (e: unknown) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  if (!rag) {
    return <div className="muted padded">Loading admin…</div>;
  }

  return (
    <div className="admin-shell thin-scroll">
      <header className="admin-top">
        <div>
          <Link to="/chat" className="link-strong">{`← Back to chat`}</Link>
          <h1 className="h1">{`Administrator`}</h1>
          <p className="muted small">{`RAG configuration · ingestion · user lifecycle`}</p>
        </div>
        <button type="button" className="btn ghost small" onClick={() => logout()}>
          Sign out
        </button>
      </header>

      {msg && <div className="pill info banner">{msg}</div>}

      <section className="admin-grid">
        <article className="card">
          <h2>RAG controls</h2>
          <form
            className="grid-form"
            onSubmit={(ev) => {
              ev.preventDefault();
            }}
          >
            <label>
              Chunk size
              <input
                className="input"
                type="number"
                value={rag.chunk_size}
                onChange={(ev) =>
                  setRag((prev) =>
                    prev
                      ? {
                          ...prev,
                          chunk_size: Number(ev.target.value),
                        }
                      : prev,
                  )
                }
                min={128}
              />
            </label>
            <label>
              Overlap
              <input
                className="input"
                type="number"
                value={rag.chunk_overlap}
                onChange={(ev) =>
                  setRag((prev) => (prev ? { ...prev, chunk_overlap: Number(ev.target.value) } : prev))
                }
                min={0}
              />
            </label>
            <label>
              Top K
              <input
                className="input"
                type="number"
                value={rag.top_k}
                min={1}
                onChange={(ev) => setRag((prev) => (prev ? { ...prev, top_k: Number(ev.target.value) } : prev))}
              />
            </label>
            <label>
              Temperature
              <input
                className="input"
                type="number"
                step="0.05"
                value={rag.temperature}
                onChange={(ev) =>
                  setRag((prev) =>
                    prev
                      ? {
                          ...prev,
                          temperature: Number(ev.target.value),
                        }
                      : prev,
                  )
                }
              />
            </label>
            <label className="span-2">
              Max context chars
              <input
                className="input"
                type="number"
                value={rag.max_context_chars}
                min={500}
                onChange={(ev) =>
                  setRag((prev) =>
                    prev
                      ? {
                          ...prev,
                          max_context_chars: Number(ev.target.value),
                        }
                      : prev,
                  )
                }
              />
            </label>
            <label className="span-2 chk">
              <input
                type="checkbox"
                checked={rag.enable_translation}
                onChange={(ev) =>
                  setRag((prev) =>
                    prev
                      ? {
                          ...prev,
                          enable_translation: ev.target.checked,
                        }
                      : prev,
                  )
                }
              />
              Translate queries · multilingual answers via prompts
            </label>
            <label className="span-2 chk">
              <input
                type="checkbox"
                checked={rag.ingestion_enabled}
                onChange={(ev) =>
                  setRag((prev) =>
                    prev
                      ? {
                          ...prev,
                          ingestion_enabled: ev.target.checked,
                        }
                      : prev,
                  )
                }
              />
              Ingestion enabled
            </label>
            <label className="span-2 chk">
              <input
                type="checkbox"
                checked={rag.sync_simulate_sharepoint}
                onChange={(ev) =>
                  setRag((prev) =>
                    prev
                      ? {
                          ...prev,
                          sync_simulate_sharepoint: ev.target.checked,
                        }
                      : prev,
                  )
                }
              />
              Cron-sync simulated SharePoint folder
            </label>
            <label className="span-2">
              Embedding override (leave blank for default env)
              <input
                className="input"
                value={rag.embedding_model_override}
                onChange={(ev) =>
                  setRag((prev) =>
                    prev
                      ? {
                          ...prev,
                          embedding_model_override: ev.target.value,
                        }
                      : prev,
                  )
                }
              />
            </label>
            <label className="span-2">
              Chat model override
              <input
                className="input"
                value={rag.llm_model_override}
                onChange={(ev) =>
                  setRag((prev) =>
                    prev
                      ? {
                          ...prev,
                          llm_model_override: ev.target.value,
                        }
                      : prev,
                  )
                }
              />
            </label>
            <div className="span-2 row gap">
              <button
                disabled={busy}
                type="button"
                className="btn primary"
                onClick={() =>
                  saveRag({
                    chunk_size: rag.chunk_size,
                    chunk_overlap: rag.chunk_overlap,
                    top_k: rag.top_k,
                    temperature: rag.temperature,
                    max_context_chars: rag.max_context_chars,
                    enable_translation: rag.enable_translation,
                    ingestion_enabled: rag.ingestion_enabled,
                    sync_simulate_sharepoint: rag.sync_simulate_sharepoint,
                    embedding_model_override: rag.embedding_model_override,
                    llm_model_override: rag.llm_model_override,
                  })
                }
              >
                Apply RAG parameters
              </button>
              <button disabled={busy} type="button" className="btn secondary" onClick={() => void onSyncNow()}>
                Sync folder now (cron simulated)
              </button>
              <button disabled={busy} type="button" className="btn ghost small" onClick={() => refresh().catch(() => {})}>
                Refresh data
              </button>
            </div>
          </form>
          <div className="muted small muted-block">
            {`Cron schedule is read from backend env (\`INGEST_CRON\`, default every 15m).`}
          </div>
        </article>

        <article className="card">
          <div className="row space-between gap">
            <h2>Ingest documents</h2>
            <label className="btn ghost small pill-btn">
              {`Upload`}
              <input disabled={busy} hidden type="file" accept=".pdf,.docx,.pptx,.txt,.md" onChange={(e) => void onUpload(e)} />
            </label>
          </div>
          <table className="tbl">
            <thead>
              <tr>
                <th>Filename</th>
                <th>Source</th>
                <th>Indexed</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id}>
                  <td className="wrap">{d.filename}</td>
                  <td>{d.source}</td>
                  <td>{d.indexed ? "yes" : "no"}</td>
                  <td className="row gap">
                    <button
                      disabled={busy}
                      type="button"
                      className="btn ghost xs"
                      onClick={async () => {
                        await adminDocReindex(tk, d.id).catch(console.error);
                        await refresh().catch(console.error);
                      }}
                    >
                      Reindex
                    </button>
                    <button
                      disabled={busy}
                      type="button"
                      className="btn ghost xs warn"
                      onClick={async () => {
                        // eslint-disable-next-line no-alert
                        if (!window.confirm(`Delete ${d.filename}?`)) return;
                        await adminDocDelete(tk, d.id).catch(console.error);
                        await refresh().catch(console.error);
                      }}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </article>

        <article className="card">
          <h2>Users</h2>
          <form className="stack" onSubmit={(ev) => void onCreateUser(ev)}>
            <div className="row gap">
              <label className="grow">
                Username
                <input className="input" required value={newUserName} onChange={(ev) => setNewUserName(ev.target.value)} />
              </label>
              <label className="grow">
                Password (min 8)
                <input
                  required
                  className="input"
                  type="password"
                  minLength={8}
                  value={newUserPass}
                  onChange={(ev) => setNewUserPass(ev.target.value)}
                />
              </label>
              <label>
                Role
                <select
                  className="select"
                  value={newUserRole}
                  onChange={(ev) => setNewUserRole(ev.target.value as "admin" | "user")}
                >
                  <option value="user">{`standard`}</option>
                  <option value="admin">{`administrator`}</option>
                </select>
              </label>
            </div>
            <button disabled={busy} type="submit" className="btn secondary">
              {`Create managed user`}
            </button>
          </form>
        </article>
      </section>
    </div>
  );
}
