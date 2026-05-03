import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useMemo,
  useEffect,
  useState,
} from "react";
import { fetchMe, type UserSelf } from "../api";

const TOKEN_KEY = "secure-know-ai-token";

type Ctx = {
  token: string | null;
  user: UserSelf | null;
  loading: boolean;
  setToken: (t: string | null) => void;
  refreshMe: () => Promise<void>;
  logout: () => void;
};

const AuthCtx = createContext<Ctx | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const [user, setUser] = useState<UserSelf | null>(null);
  const [loading, setLoading] = useState(true);

  const setToken = useCallback((t: string | null) => {
    setTokenState(t);
    if (t) localStorage.setItem(TOKEN_KEY, t);
    else localStorage.removeItem(TOKEN_KEY);
  }, []);

  const refreshMe = useCallback(async () => {
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await fetchMe(token);
      setUser(me);
    } catch {
      setUser(null);
      setToken(null);
    } finally {
      setLoading(false);
    }
  }, [token, setToken]);

  useEffect(() => {
    refreshMe().catch(() => {});
  }, [refreshMe]);

  const logout = useCallback(() => setToken(null), [setToken]);

  const val = useMemo(
    () => ({ token, user, loading, setToken, refreshMe, logout }),
    [token, user, loading, setToken, refreshMe, logout],
  );

  return <AuthCtx.Provider value={val}>{children}</AuthCtx.Provider>;
}

export function useAuth() {
  const v = useContext(AuthCtx);
  if (!v) throw new Error("useAuth missing provider");
  return v;
}
