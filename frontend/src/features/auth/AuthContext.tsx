import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import * as authApi from "../../api/auth";
import type { Role, User } from "../../api/types";
import { clearToken, getToken, setToken } from "../../lib/token";

interface AuthState {
  user: User | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<User>;
  signUp: (body: { email: string; password: string; full_name: string; role: "student" | "issuer" }) => Promise<User>;
  signOut: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function homePath(role: Role): string {
  return role === "admin" ? "/admin" : role === "issuer" ? "/issuer" : "/wallet";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(() => getToken() !== null);
  const queryClient = useQueryClient();

  const signOut = useCallback(() => {
    clearToken();
    setUser(null);
    queryClient.clear(); // never show the previous user's cached data
  }, [queryClient]);

  useEffect(() => {
    if (!getToken()) return;
    authApi
      .me()
      .then(setUser)
      .catch(() => clearToken())
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const handler = () => signOut();
    window.addEventListener("skillpass:signed-out", handler);
    return () => window.removeEventListener("skillpass:signed-out", handler);
  }, [signOut]);

  const value = useMemo<AuthState>(
    () => ({
      user,
      loading,
      signIn: async (email, password) => {
        const res = await authApi.login(email, password);
        queryClient.clear();
        setToken(res.access_token);
        setUser(res.user);
        return res.user;
      },
      signUp: async (body) => {
        const res = await authApi.register(body);
        queryClient.clear();
        setToken(res.access_token);
        setUser(res.user);
        return res.user;
      },
      signOut,
    }),
    [user, loading, signOut, queryClient],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
