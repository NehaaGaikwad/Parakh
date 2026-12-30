import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type AuthUser, type DeletionStatus } from "../api/client";
import { labelReports } from "../lib/labelReports";
import { clearMarksCache, setMarksScope } from "../lib/productMarks";

export type AuthState = { status: "loading" } | { status: "signedOut" } | { status: "signedIn"; user: AuthUser };

type AuthApi = {
  state: AuthState;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  /** Permanently deletes the account and its private data after re-checking the password. */
  deleteAccount: (password: string) => Promise<DeletionStatus>;
};

const AuthContext = createContext<AuthApi | null>(null);

// Scope the local report cache before anything renders for this user.
const apply = (user: AuthUser | null): AuthState => {
  labelReports.setScope(user ? user.id : "signed-out");
  setMarksScope(user ? user.id : null);
  return user ? { status: "signedIn", user } : { status: "signedOut" };
};

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });

  useEffect(() => {
    let active = true;
    api.currentUser().then((user) => { if (active) setState(apply(user)); }).catch(() => { if (active) setState(apply(null)); });
    return () => { active = false; };
  }, []);

  const login = useCallback(async (email: string, password: string) => { setState(apply(await api.login(email, password))); }, []);
  const register = useCallback(async (email: string, password: string) => { setState(apply(await api.register(email, password))); }, []);
  const logout = useCallback(async () => {
    try { await api.logout(); } finally { setState(apply(null)); }
  }, []);

  const deleteAccount = useCallback(async (password: string) => {
    const status = await api.deleteAccount(password);
    // The server has removed everything it holds; remove this browser's per-user caches too.
    labelReports.clearScope();
    clearMarksCache();
    setState(apply(null));
    return status;
  }, []);

  const value = useMemo(() => ({ state, login, register, logout, deleteAccount }), [state, login, register, logout, deleteAccount]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthApi {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider.");
  return context;
}
