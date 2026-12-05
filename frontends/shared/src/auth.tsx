import React, { createContext, useContext, useEffect, useState } from "react";
import { apiFetch, getAuthToken, setAuthToken } from "./api";

export interface DemoUser {
  id: string;
  username: string;
  full_name: string;
  email: string;
  role: string;
  firm_affiliation: string | null;
  lsk_admission_no: string | null;
}

interface AuthCtx {
  user: DemoUser | null;
  demoUsers: DemoUser[];
  aiEnabled: boolean;
  loading: boolean;
  switchUser: (username: string) => Promise<void>;
  loginWithPassword: (username: string, password: string) => Promise<void>;
  toggleAi: (enabled: boolean) => Promise<void>;
  resetSeed: () => Promise<void>;
  refreshConfig: () => Promise<void>;
}

const Context = createContext<AuthCtx>({
  user: null,
  demoUsers: [],
  aiEnabled: true,
  loading: true,
  switchUser: async () => undefined,
  loginWithPassword: async () => undefined,
  toggleAi: async () => undefined,
  resetSeed: async () => undefined,
  refreshConfig: async () => undefined,
});

export function AuthProvider({
  children,
  defaultUsername = "counsel2",
}: {
  children: React.ReactNode;
  defaultUsername?: string;
}) {
  const [user, setUser] = useState<DemoUser | null>(null);
  const [demoUsers, setDemoUsers] = useState<DemoUser[]>([]);
  const [aiEnabled, setAiEnabled] = useState(true);
  const [loading, setLoading] = useState(true);

  const refreshConfig = async () => {
    try {
      const cfg = await apiFetch<{ ai_enabled: boolean }>("/api/config");
      setAiEnabled(cfg.ai_enabled);
    } catch {
      // backend may still be starting
    }
  };

  const switchUser = async (username: string) => {
    const res = await apiFetch<{ access_token: string; user: DemoUser }>("/api/auth/demo-switch", {
      method: "POST",
      body: JSON.stringify({ username }),
    });
    setAuthToken(res.access_token);
    setUser(res.user);
  };

  const loginWithPassword = async (username: string, password: string) => {
    const res = await apiFetch<{ access_token: string; user: DemoUser }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    setAuthToken(res.access_token);
    setUser(res.user);
  };

  useEffect(() => {
    (async () => {
      try {
        const [users] = await Promise.all([
          apiFetch<DemoUser[]>("/api/auth/demo-users"),
          refreshConfig(),
        ]);
        setDemoUsers(users);
        if (getAuthToken()) {
          try {
            const me = await apiFetch<DemoUser>("/api/auth/me");
            setUser(me);
            setLoading(false);
            return;
          } catch {
            setAuthToken(null);
          }
        }
        const preferred = users.find((u) => u.username === defaultUsername) || users[0];
        if (preferred) {
          await switchUser(preferred.username);
        }
      } catch {
        // handled cleanly in UI
      } finally {
        setLoading(false);
      }
    })();
  }, [defaultUsername]);

  const toggleAi = async (enabled: boolean) => {
    const res = await apiFetch<{ ai_enabled: boolean }>("/api/admin/ai-toggle", {
      method: "POST",
      body: JSON.stringify({ enabled }),
    });
    setAiEnabled(res.ai_enabled);
  };

  const resetSeed = async () => {
    await apiFetch("/api/admin/reset-seed", { method: "POST" });
    await refreshConfig();
    if (user) {
      await switchUser(user.username);
    }
  };

  return (
    <Context.Provider
      value={{
        user,
        demoUsers,
        aiEnabled,
        loading,
        switchUser,
        loginWithPassword,
        toggleAi,
        resetSeed,
        refreshConfig,
      }}
    >
      {children}
    </Context.Provider>
  );
}

export function useAuth() {
  return useContext(Context);
}
