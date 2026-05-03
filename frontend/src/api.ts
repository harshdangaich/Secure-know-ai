const raw = import.meta.env.VITE_API_BASE_URL as string | undefined;
export const API_BASE = raw?.replace(/\/$/, "") ?? "";

async function wrap<T>(res: Response, empty: T): Promise<T> {
  if (res.ok) return (await res.json()) as T;
  let msg = `${res.status}`;
  try {
    const body = await res.json();
    if (body.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
  } catch {
    /* noop */
  }
  throw new Error(msg);
}

export interface UserSelf {
  id: number;
  username: string;
  role: "admin" | "user";
  preferred_locale: string;
}

export function authHeader(token: string) {
  return { Authorization: `Bearer ${token}` };
}

export async function login(username: string, password: string) {
  const body = new URLSearchParams({ username, password }).toString();
  const res = await fetch(`${API_BASE}/api/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  return wrap<{ access_token: string; token_type: string }>(res, { access_token: "", token_type: "bearer" });
}

export async function bootstrap(username: string, password: string) {
  const res = await fetch(`${API_BASE}/api/auth/bootstrap`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  await wrap<{ id: number }>(res, { id: 0 });
}

export async function fetchMe(token: string) {
  const res = await fetch(`${API_BASE}/api/auth/me`, { headers: authHeader(token) });
  return wrap<UserSelf>(res, {} as UserSelf);
}

export async function patchLocale(token: string, locale: string) {
  await fetch(`${API_BASE}/api/auth/me/locale`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeader(token) },
    body: JSON.stringify({ locale }),
  });
}

export interface ChatSessionBrief {
  id: number;
  title: string;
}

export async function fetchSessions(token: string) {
  const res = await fetch(`${API_BASE}/api/chat/sessions`, { headers: authHeader(token) });
  return wrap<ChatSessionBrief[]>(res, []);
}

export async function createSession(token: string) {
  const res = await fetch(`${API_BASE}/api/chat/sessions`, {
    method: "POST",
    headers: authHeader(token),
  });
  return wrap<ChatSessionBrief>(res, { id: 0, title: "" });
}

export interface ChatHisMsg {
  id: number;
  role: string;
  content: string;
}

export async function fetchHistory(token: string, sessionId: number) {
  const res = await fetch(`${API_BASE}/api/chat/sessions/${sessionId}`, { headers: authHeader(token) });
  return wrap<{ messages: ChatHisMsg[] }>(res, { messages: [] });
}

export async function streamChat(opts: {
  token: string;
  message: string;
  sessionId?: number | null;
  locale?: string;
  onDelta: (t: string) => void;
  onSession?: (sid: number) => void;
}): Promise<string> {
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeader(opts.token) },
    body: JSON.stringify({
      message: opts.message,
      session_id: opts.sessionId ?? null,
      locale: opts.locale || null,
    }),
  });
  if (!res.ok) {
    let msg = `${res.status}`;
    try {
      const body = await res.json();
      if (body.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* noop */
    }
    throw new Error(msg);
  }
  const reader = res.body?.getReader();
  if (!reader) throw new Error("No reader");
  const dec = new TextDecoder();
  let buf = "";
  let assembled = "";
  // eslint-disable-next-line no-constant-condition
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const parts = buf.split("\n\n");
    buf = parts.pop() ?? "";
    for (const part of parts) {
      const line = part.startsWith("data: ") ? part.slice(6) : part.trim();
      if (!line) continue;
      try {
        const ev = JSON.parse(line) as { type: string; token?: string; session_id?: number; content?: string };
        if (ev.type === "delta" && ev.token) {
          assembled += ev.token;
          opts.onDelta(ev.token);
        }
        if (ev.type === "session" && ev.session_id && opts.onSession) opts.onSession(ev.session_id);
        if (ev.type === "done" && typeof ev.content === "string") assembled = ev.content;
      } catch {
        /* skip parse errors */
      }
    }
  }
  return assembled;
}

export interface RagConfig {
  id: number;
  chunk_size: number;
  chunk_overlap: number;
  top_k: number;
  temperature: number;
  max_context_chars: number;
  enable_translation: boolean;
  ingestion_enabled: boolean;
  sync_simulate_sharepoint: boolean;
  embedding_model_override: string;
  llm_model_override: string;
  updated_at?: string;
}

export interface DocRow {
  id: number;
  filename: string;
  mime: string;
  source: string;
  indexed: boolean;
  created_at?: string;
}

export async function adminRagGet(token: string) {
  const res = await fetch(`${API_BASE}/api/admin/rag-config`, { headers: authHeader(token) });
  return wrap<RagConfig>(res, {} as RagConfig);
}

export async function adminRagPatch(token: string, patch: Partial<RagConfig>) {
  const res = await fetch(`${API_BASE}/api/admin/rag-config`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...authHeader(token) },
    body: JSON.stringify(patch),
  });
  return wrap<RagConfig>(res, {} as RagConfig);
}

export async function adminDocsList(token: string) {
  const res = await fetch(`${API_BASE}/api/admin/documents`, { headers: authHeader(token) });
  return wrap<DocRow[]>(res, []);
}

export async function adminUpload(token: string, file: File) {
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch(`${API_BASE}/api/admin/documents/upload`, {
    method: "POST",
    headers: authHeader(token),
    body: fd,
  });
  return wrap<DocRow>(res, {} as DocRow);
}

export async function adminDocDelete(token: string, id: number) {
  const res = await fetch(`${API_BASE}/api/admin/documents/${id}`, {
    method: "DELETE",
    headers: authHeader(token),
  });
  if (!res.ok) {
    let msg = `${res.status}`;
    try {
      const body = await res.json();
      if (body.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* noop */
    }
    throw new Error(msg);
  }
}

export async function adminDocReindex(token: string, id: number) {
  const res = await fetch(`${API_BASE}/api/admin/documents/${id}/reindex`, {
    method: "POST",
    headers: authHeader(token),
  });
  return wrap<DocRow>(res, {} as DocRow);
}

export async function adminSharePointSync(token: string) {
  const res = await fetch(`${API_BASE}/api/admin/sync/simulated-sharepoint`, {
    method: "POST",
    headers: authHeader(token),
  });
  if (!res.ok) {
    let msg = `${res.status}`;
    try {
      const body = await res.json();
      if (body.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* noop */
    }
    throw new Error(msg);
  }
}

export async function adminCreateUser(token: string, payload: {
  username: string;
  password: string;
  role: "admin" | "user";
}) {
  const res = await fetch(`${API_BASE}/api/admin/users`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeader(token) },
    body: JSON.stringify(payload),
  });
  return wrap<{ id: number; username: string; role: string }>(res, { id: 0, username: "", role: "user" });
}
