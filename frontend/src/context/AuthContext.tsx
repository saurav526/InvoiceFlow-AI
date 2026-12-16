import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, getToken, setToken } from "../api/client";
import type { User } from "../types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (payload: {
    email: string;
    password: string;
    full_name: string;
    organization_name: string;
  }) => Promise<void>;
  googleLogin: (idToken: string) => Promise<void>;
  logout: () => Promise<void>;
}

const USER_CACHE_KEY = "invoiceflow_user";

function getCachedUser(): User | null {
  try {
    const raw = localStorage.getItem(USER_CACHE_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

function setCachedUser(user: User | null): void {
  try {
    if (user) {
      localStorage.setItem(USER_CACHE_KEY, JSON.stringify(user));
    } else {
      localStorage.removeItem(USER_CACHE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(() => (getToken() ? getCachedUser() : null));
  const [loading, setLoading] = useState<boolean>(() => Boolean(getToken() && !getCachedUser()));

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setCachedUser(null);
      setLoading(false);
      return;
    }
    api
      .me()
      .then((u) => {
        setUser(u);
        setCachedUser(u);
      })
      .catch(() => {
        setToken(null);
        setCachedUser(null);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.login(email, password);
    setToken(res.access_token);
    const profile = res.user ?? (await api.me());
    setCachedUser(profile);
    setUser(profile);
  }, []);

  const signup = useCallback(
    async (payload: {
      email: string;
      password: string;
      full_name: string;
      organization_name: string;
    }) => {
      const res = await api.signup(payload);
      setToken(res.access_token);
      const profile = res.user ?? (await api.me());
      setCachedUser(profile);
      setUser(profile);
    },
    []
  );

  const googleLogin = useCallback(async (idToken: string) => {
    const res = await api.googleLogin(idToken);
    setToken(res.access_token);
    const profile = res.user ?? (await api.me());
    setCachedUser(profile);
    setUser(profile);
  }, []);

  const logout = useCallback(async () => {
    try {
      if (getToken()) {
        await api.logout();
      }
    } catch {
      // Clear local session even if backend logout fails
    } finally {
      setToken(null);
      setCachedUser(null);
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, signup, googleLogin, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
