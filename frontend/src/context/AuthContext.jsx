import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { api, setCSRF } from "../lib/api";

const AuthContext = createContext(null);
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [config, setConfig] = useState({});
  const [plans, setPlans] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const generation = useRef(0);

  const setSession = useCallback((data) => {
    generation.current += 1;
    if (Object.hasOwn(data, "csrf_token")) setCSRF(data.csrf_token);
    else if (data.user === null) setCSRF(null);
    if (Object.hasOwn(data, "user")) setUser(data.user);
  }, []);

  const refreshUser = useCallback(async () => {
    const current = generation.current;
    try {
      const data = await api("/api/auth/me");
      if (current === generation.current) setUser(data.user || null);
      return data.user || null;
    } catch (failure) {
      if (failure.status !== 401) throw failure;
      if (current === generation.current) setSession({ user: null });
      return null;
    }
  }, [setSession]);

  useEffect(() => {
    const controller = new AbortController();
    let mounted = true;
    setLoading(true);
    setError(null);
    (async () => {
      try {
        const [settings, catalog] = await Promise.all([
          api("/api/auth/config", { signal: controller.signal }),
          api("/api/plans", { signal: controller.signal }),
        ]);
        await api("/api/auth/csrf", { signal: controller.signal });
        const session = await api("/api/auth/me", {
          signal: controller.signal,
        }).catch((failure) => {
          if (failure.status === 401) return { user: null };
          throw failure;
        });
        if (mounted) {
          setConfig(settings);
          setPlans(catalog.plans || []);
          setUser(session.user || null);
        }
      } catch (failure) {
        if (mounted && failure.name !== "AbortError") setError(failure.message);
      } finally {
        if (mounted) setLoading(false);
      }
    })();
    return () => {
      mounted = false;
      controller.abort();
    };
  }, [attempt]);

  useEffect(() => {
    const expired = () => setSession({ user: null, csrf_token: null });
    window.addEventListener("asloob:unauthorized", expired);
    return () => window.removeEventListener("asloob:unauthorized", expired);
  }, [setSession]);

  const logout = useCallback(async () => {
    await api("/api/auth/logout", { method: "POST", json: {} });
    setSession({ user: null, csrf_token: null });
  }, [setSession]);
  const value = useMemo(
    () => ({
      user,
      config,
      plans,
      loading,
      error,
      refreshUser,
      setSession,
      logout,
      retry: () => setAttempt((value) => value + 1),
    }),
    [user, config, plans, loading, error, refreshUser, setSession, logout],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
