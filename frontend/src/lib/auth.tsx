"use client";

import { useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { api } from "./client";
import { readReferral, readTokens, writeReferral, writeTokens } from "./storage";
import type { TokenPair, User, Workspace } from "./types";

interface AuthValue {
  user: User | null;
  workspace: Workspace | null;
  token: string | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signUp: (email: string, password: string, name: string) => Promise<void>;
  signOut: () => void;
  reloadWorkspace: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadWorkspace = useCallback(async () => {
    const workspaces = await api.workspaces.list();
    if (workspaces.length > 0) setWorkspace(workspaces[0]);
    else setWorkspace(null);
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      const stored = readTokens();
      if (!stored) {
        if (!cancelled) setLoading(false);
        return;
      }
      setToken(stored.access_token);
      try {
        const me = await api.auth.me();
        if (cancelled) return;
        setUser(me.user);
        await loadWorkspace();
      } catch {
        // Токен истёк и обновить не удалось — начинаем с чистого листа.
        writeTokens(null);
        setToken(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    bootstrap();
    return () => {
      cancelled = true;
    };
  }, [loadWorkspace]);

  const applySession = useCallback(
    async (tokens: TokenPair) => {
      writeTokens(tokens);
      setToken(tokens.access_token);
      const me = await api.auth.me();
      setUser(me.user);
      await loadWorkspace();
    },
    [loadWorkspace],
  );

  const signIn = useCallback(
    async (email: string, password: string) => {
      const tokens = await api.auth.login(email, password);
      await applySession(tokens);
      router.push("/dashboard");
    },
    [applySession, router],
  );

  const signUp = useCallback(
    async (email: string, password: string, name: string) => {
      const result = await api.auth.register(email, password, name, readReferral());
      writeReferral(null);
      await applySession(result.tokens);
      router.push("/dashboard");
    },
    [applySession, router],
  );

  const signOut = useCallback(() => {
    writeTokens(null);
    setToken(null);
    setUser(null);
    setWorkspace(null);
    router.push("/login");
  }, [router]);

  const value = useMemo(
    () => ({
      user,
      workspace,
      token,
      loading,
      signIn,
      signUp,
      signOut,
      reloadWorkspace: loadWorkspace,
    }),
    [user, workspace, token, loading, signIn, signUp, signOut, loadWorkspace],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
