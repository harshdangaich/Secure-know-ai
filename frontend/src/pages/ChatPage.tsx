import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  createSession,
  fetchHistory,
  fetchSessions,
  patchLocale,
  streamChat,
  type ChatHisMsg,
} from "../api";
import { useAuth } from "../context/AuthContext";

type MsgUi = ChatHisMsg;

export default function ChatPage() {
  const { token, user, logout, refreshMe } = useAuth();
  const tk = token!;

  const [sessions, setSessions] = useState<{ id: number; title: string }[]>([]);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const [messages, setMessages] = useState<MsgUi[]>([]);
  const [input, setInput] = useState("");
  const [locale, setLocale] = useState(user?.preferred_locale || "en");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const endRef = useRef<HTMLDivElement>(null);

  const scrollDown = () => endRef.current?.scrollIntoView({ behavior: "smooth" });

  const loadSessions = useCallback(async () => {
    try {
      const list = await fetchSessions(tk);
      setSessions(list);
    } catch {
      /* quiet */
    }
  }, [tk]);

  useEffect(() => {
    loadSessions().catch(() => {});
  }, [loadSessions]);

  useEffect(() => {
    setLocale(user?.preferred_locale || "en");
  }, [user?.preferred_locale]);

  useEffect(() => {
    if (!sessionId) {
      setMessages([]);
      return;
    }
    (async () => {
      try {
        const hist = await fetchHistory(tk, sessionId);
        setMessages(hist.messages);
        queueMicrotask(scrollDown);
      } catch {
        setMessages([]);
      }
    })().catch(() => {});
  }, [tk, sessionId]);

  useEffect(() => {
    scrollDown();
  }, [messages]);

  const onNewChat = async () => {
    setErr(null);
    try {
      const s = await createSession(tk);
      setSessions((prev) => [s, ...prev]);
      setSessionId(s.id);
      setMessages([]);
    } catch {
      setErr("Could not start session");
    }
  };

  const onLocalePersist = async (code: string) => {
    setLocale(code);
    try {
      await patchLocale(tk, code);
      await refreshMe();
    } catch {
      /* optional */
    }
  };

  const onSend = async (e?: FormEvent) => {
    e?.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || busy || !sessionId) {
      if (!sessionId && trimmed) await onNewThenSend(trimmed);
      return;
    }
    await runStream(trimmed, sessionId);
  };

  const onNewThenSend = async (text: string) => {
    setErr(null);
    setBusy(true);
    try {
      const s = await createSession(tk);
      setSessions((prev) => [s, ...prev]);
      setSessionId(s.id);
      setMessages([]);
      setInput("");
      await runStream(text, s.id, true);
      await loadSessions();
    } catch (ex: unknown) {
      setErr(ex instanceof Error ? ex.message : String(ex));
    } finally {
      setBusy(false);
    }
  };

  const runStream = async (question: string, sid: number, skipClearComposer?: boolean) => {
    if (!skipClearComposer) setInput("");
    setErr(null);
    setBusy(true);
    const tempUserId = -(Date.now());
    const optimisticUser: MsgUi = { id: tempUserId, role: "user", content: question };
    const assistantDraft: MsgUi = { id: tempUserId - 1, role: "assistant", content: "" };
    setMessages((m) => [...m, optimisticUser, assistantDraft]);
    queueMicrotask(scrollDown);

    try {
      await streamChat({
        token: tk,
        message: question,
        sessionId: sid,
        locale: locale || undefined,
        onDelta: (t: string) =>
          setMessages((msgs) =>
            msgs.map((row) =>
              row.id === assistantDraft.id ? { ...row, content: row.content + t } : row,
            ),
          ),
        onSession: (realSid: number) => {
          setSessionId(realSid);
          loadSessions().catch(() => {});
        },
      });
      queueMicrotask(scrollDown);

      await loadSessions();
      try {
        const hist = await fetchHistory(tk, sid);
        setMessages(hist.messages);
      } catch {
        /**/
      }
    } catch (ex: unknown) {
      setErr(ex instanceof Error ? ex.message : String(ex));
      setMessages((m) =>
        m.map((row) =>
          row.id === assistantDraft.id ? { ...row, content: row.content + `\n\n_(stream error)_` } : row,
        ),
      );
    } finally {
      setBusy(false);
    }
  };

  const canSendWithoutSession = input.trim().length > 0;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-head">
          <div className="brand-inline">
            <span className="logo-dot tiny" aria-hidden />
            <span className="strong">{`Secure Know`}</span>
          </div>
          <button type="button" className="btn ghost small" onClick={onNewChat}>
            + New chat
          </button>
        </div>
        <nav className="session-list">
          {sessions.map((s) => (
            <button
              type="button"
              key={s.id}
              className={`session-item ${s.id === sessionId ? "active" : ""}`}
              onClick={() => setSessionId(s.id)}
              title={s.title}
            >
              {s.title || `Chat #${String(s.id)}`}
            </button>
          ))}
        </nav>
        <div className="sidebar-footer">
          {user?.role === "admin" && (
            <Link className="link-btn" to="/admin">
              {`Admin panel`}
            </Link>
          )}
          <button type="button" className="link-btn mute" onClick={() => logout()}>
            Sign out ({user?.username ?? "—"})
          </button>
        </div>
      </aside>

      <main className="chat-pane">
        <header className="chat-header">
          <div>
            <h2 className="chat-title">{`Ask your documents`}</h2>
            <p className="muted small">{`RAG grounding · streaming · multilingual answers`}</p>
          </div>
          <div className="row gap">
            <label className="inline">
              <span className="muted small">{`Locale `}</span>
              <select
                className="select"
                value={locale}
                onChange={(e) => void onLocalePersist(e.target.value)}
              >
                <option value="">Default</option>
                <option value="en">English</option>
                <option value="es">Español</option>
                <option value="fr">Français</option>
                <option value="hi">हिन्दी</option>
                <option value="de">Deutsch</option>
                <option value="zh">中文</option>
                <option value="ja">日本語</option>
              </select>
            </label>
          </div>
        </header>

        <section className="chat-scroll thin-scroll">
          {messages.length === 0 && (
            <div className="empty-chat">
              <p className="h3">{`Start a secured conversation.`}</p>
              <p className="muted">
                Upload PDFs/DOCX in the Admin panel · drop docs into `/data/sync_source` volume for cron sync · then ask
                away.
              </p>
              <button type="button" className="btn secondary" disabled={busy} onClick={() => void onNewChat()}>
                {`New blank chat`}
              </button>
              {!sessionId && canSendWithoutSession && (
                <p className="hint">{`Tip: type below and Send — we'll open a chat for you.`}</p>
              )}
            </div>
          )}
          {messages.map((m) => (
            <div key={`${String(m.id)}-${m.role}`} className={`bubble ${m.role}`}>
              <div className="bubble-meta">{m.role === "assistant" ? "Assistant" : "You"}</div>
              <div className="bubble-body">
                {m.role === "assistant" ? (
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                ) : (
                  <p>{m.content}</p>
                )}
              </div>
            </div>
          ))}
          <div ref={endRef} />
        </section>

        {err && <div className="banner-error">{err}</div>}

        <form className="composer" onSubmit={(e) => void onSend(e)}>
          {!sessionId && (
            <p className="composer-hint muted small">{`No session selected — we'll create one automatically when you send.`}</p>
          )}
          <textarea
            className="textarea"
            placeholder="Ask a question grounded in organizational documents…"
            rows={4}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void onSend();
              }
            }}
            disabled={busy}
          />
          <div className="composer-actions">
            <span className="muted small">{`Shift+Enter new line · Enter sends`}</span>
            <button type="submit" className="btn primary" disabled={busy || (!sessionId ? !canSendWithoutSession : !input.trim())}>
              {busy ? "Thinking…" : "Send"}
            </button>
          </div>
        </form>
      </main>
    </div>
  );
}
