import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (cfg: {
            client_id: string;
            callback: (resp: { credential: string }) => void;
          }) => void;
          renderButton: (el: HTMLElement, opts: Record<string, unknown>) => void;
        };
      };
    };
  }
}

const GOOGLE_CLIENT_ID_CACHE_KEY = "invoiceflow_google_client_id";

function getInitialGoogleClientId(): string | null {
  const envId = (import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined)?.trim();
  if (envId) return envId;
  try {
    return sessionStorage.getItem(GOOGLE_CLIENT_ID_CACHE_KEY);
  } catch {
    return null;
  }
}

export const LoginPage: React.FC = () => {
  const { login, signup, googleLogin } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [googleClientId, setGoogleClientId] = useState<string | null>(getInitialGoogleClientId);
  const [googleConfigLoading, setGoogleConfigLoading] = useState<boolean>(
    () => getInitialGoogleClientId() === null
  );
  const [googleSigningIn, setGoogleSigningIn] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const googleLoginRef = useRef(googleLogin);
  googleLoginRef.current = googleLogin;

  useEffect(() => {
    let active = true;
    api
      .googleConfig()
      .then((cfg) => {
        if (!active) return;
        if (cfg.enabled && cfg.client_id) {
          setGoogleClientId(cfg.client_id);
          try {
            sessionStorage.setItem(GOOGLE_CLIENT_ID_CACHE_KEY, cfg.client_id);
          } catch {
            // ignore storage errors
          }
        } else if (!import.meta.env.VITE_GOOGLE_CLIENT_ID) {
          setGoogleClientId(null);
          try {
            sessionStorage.removeItem(GOOGLE_CLIENT_ID_CACHE_KEY);
          } catch {
            // ignore
          }
        }
      })
      .catch(() => {})
      .finally(() => {
        if (active) setGoogleConfigLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void import("../components/Layout");
      void import("./DashboardPage");
    }, 300);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    if (!googleClientId) return;
    let cancelled = false;
    let timer: number | undefined;

    const initGoogleButton = () => {
      if (cancelled) return false;
      const target = document.getElementById("google-signin-btn");
      if (!window.google?.accounts?.id || !target) return false;
      target.innerHTML = "";
      window.google.accounts.id.initialize({
        client_id: googleClientId,
        callback: async (resp) => {
          setError(null);
          setGoogleSigningIn(true);
          try {
            await googleLoginRef.current(resp.credential);
            navigate("/");
          } catch (err) {
            setError(err instanceof Error ? err.message : "Google Sign-In failed");
          } finally {
            setGoogleSigningIn(false);
          }
        },
      });
      window.google.accounts.id.renderButton(target, {
        theme: "outline",
        size: "large",
        width: 360,
      });
      return true;
    };

    if (!initGoogleButton()) {
      let attempts = 0;
      timer = window.setInterval(() => {
        attempts += 1;
        if (initGoogleButton() || attempts >= 100) {
          if (timer !== undefined) window.clearInterval(timer);
        }
      }, 100);
    }

    return () => {
      cancelled = true;
      if (timer !== undefined) window.clearInterval(timer);
    };
  }, [googleClientId, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await signup({
          email,
          password,
          full_name: fullName,
          organization_name: orgName,
        });
      }
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-900 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white rounded-2xl shadow-xl p-8">
        <div className="flex items-center gap-3 mb-6">
          <div className="h-10 w-10 rounded-xl bg-indigo-600 flex items-center justify-center">
            <Sparkles className="h-6 w-6 text-white" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">InvoiceFlow AI</h1>
            <p className="text-xs text-slate-500">Agentic GST Invoice Automation</p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-1 p-1 bg-slate-100 rounded-lg mb-5 text-xs font-semibold">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`py-2 rounded-md transition ${
              mode === "login" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("signup");
              setError(null);
            }}
            className={`py-2 rounded-md transition ${
              mode === "signup" ? "bg-white text-slate-900 shadow-sm" : "text-slate-500"
            }`}
          >
            Create Account
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "signup" && (
            <>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Priya Nair"
                  className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Company / Organization
                </label>
                <input
                  type="text"
                  required
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  placeholder="Acme India Pvt Ltd"
                  className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            </>
          )}

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Work Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.in"
              className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Password</label>
            <input
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 6 characters"
              className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 px-4 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-medium text-sm transition disabled:opacity-50"
          >
            {loading
              ? mode === "login"
                ? "Signing in..."
                : "Creating account..."
              : mode === "login"
                ? "Sign in"
                : "Create Account"}
          </button>
        </form>

        {(googleClientId || googleConfigLoading) && (
          <div className="mt-5 pt-5 border-t border-slate-100 space-y-3">
            <div className="text-center text-xs text-slate-400 uppercase tracking-wide">or</div>
            {googleSigningIn ? (
              <div className="w-full py-2.5 px-4 rounded-lg border border-slate-200 bg-slate-50 text-slate-600 text-sm font-medium flex items-center justify-center gap-2">
                <span className="h-4 w-4 rounded-full border-2 border-slate-300 border-t-indigo-600 animate-spin" />
                Signing in with Google...
              </div>
            ) : googleClientId ? (
              <div id="google-signin-btn" className="flex justify-center min-h-[40px]" />
            ) : (
              <div className="w-full py-2.5 px-4 rounded-lg border border-slate-200 bg-slate-50 text-slate-500 text-sm font-medium flex items-center justify-center gap-2">
                <span className="h-4 w-4 rounded-full border-2 border-slate-300 border-t-slate-500 animate-spin" />
                Loading Google Sign-In...
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
