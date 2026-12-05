import React, { useState } from "react";
import { useAuth } from "./auth";
import { useI18n } from "./i18n";
import { AiOffBanner } from "./ui/AiOffBanner";

export type PortalId = "workbench" | "mwananchi" | "advocate" | "oversight";

const PORTAL_URLS: Record<PortalId, string> = {
  workbench: import.meta.env.VITE_WORKBENCH_URL || "http://localhost:5173",
  mwananchi: import.meta.env.VITE_MWANANCHI_URL || "http://localhost:5174",
  oversight: import.meta.env.VITE_OVERSIGHT_URL || "http://localhost:5175",
  advocate: import.meta.env.VITE_ADVOCATE_URL || "http://localhost:5176",
};

interface Props {
  activePortal: PortalId;
  children: React.ReactNode;
}

export function AppShell({ activePortal, children }: Props) {
  const { user, demoUsers, aiEnabled, switchUser, loginWithPassword, toggleAi, resetSeed } = useAuth();
  const { lang, setLang, t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [showLogin, setShowLogin] = useState(false);
  const [loginUser, setLoginUser] = useState("");
  const [loginPass, setLoginPass] = useState("");
  const [loginErr, setLoginErr] = useState<string | null>(null);

  const navItems: { id: PortalId; label: string; href: string }[] = [
    { id: "workbench", label: t("workbench"), href: PORTAL_URLS.workbench },
    { id: "mwananchi", label: t("mwananchi"), href: PORTAL_URLS.mwananchi },
    { id: "advocate", label: t("advocate"), href: PORTAL_URLS.advocate },
    { id: "oversight", label: t("oversight"), href: PORTAL_URLS.oversight },
  ];

  const canControlSystem = user && ["admin", "registry", "counsel", "leadership"].includes(user.role);

  const handleReset = async () => {
    setBusy(true);
    try {
      await resetSeed();
      window.location.reload();
    } finally {
      setBusy(false);
    }
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginErr(null);
    try {
      await loginWithPassword(loginUser.trim(), loginPass);
      setShowLogin(false);
      setLoginPass("");
    } catch (err) {
      setLoginErr((err as Error).message);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-paper text-ink">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-6">
            <span className="text-base font-bold tracking-tight text-navy">{t("appTitle")}</span>
            <nav className="flex flex-wrap gap-1" aria-label="Independent portals">
              {navItems.map((item) => {
                const active = activePortal === item.id;
                return (
                  <a
                    key={item.id}
                    href={item.href}
                    className={`rounded border px-3 py-1.5 text-sm font-medium ${
                      active
                        ? "border-navy bg-navy text-white"
                        : "border-transparent bg-transparent text-gray-700 hover:border-line hover:bg-gray-50"
                    }`}
                  >
                    {item.label}
                  </a>
                );
              })}
            </nav>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <label className="flex items-center gap-1.5 text-muted">
              <span>{t("roleLabel")}</span>
              <select
                value={user?.username || ""}
                onChange={(e) => switchUser(e.target.value)}
                className="rounded border border-line bg-white px-2 py-1 text-xs text-ink"
              >
                {demoUsers.map((u) => (
                  <option key={u.id} value={u.username}>
                    {u.full_name} ({u.role})
                  </option>
                ))}
              </select>
            </label>

            <button
              type="button"
              onClick={() => {
                setLoginUser(user?.username || "");
                setLoginErr(null);
                setShowLogin(true);
              }}
              className="rounded border border-line bg-white px-2 py-1 font-medium text-ink hover:bg-gray-50"
            >
              Sign In
            </button>

            <button
              type="button"
              onClick={() => setLang(lang === "en" ? "sw" : "en")}
              className="rounded border border-line bg-white px-2 py-1 font-medium text-ink hover:bg-gray-50"
            >
              {lang === "en" ? "EN / SW" : "SW / EN"}
            </button>

            {canControlSystem && (
              <>
                <button
                  type="button"
                  onClick={() => toggleAi(!aiEnabled)}
                  className={`rounded border px-2 py-1 font-medium ${
                    aiEnabled
                      ? "border-emerald-700 bg-emerald-50 text-emerald-900"
                      : "border-amber-700 bg-amber-50 text-amber-900"
                  }`}
                >
                  {aiEnabled ? t("aiOn") : t("aiOff")}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleReset}
                  className="rounded border border-line bg-white px-2 py-1 font-medium text-ink hover:bg-gray-50 disabled:opacity-50"
                >
                  {busy ? "Resetting..." : t("resetSeed")}
                </button>
              </>
            )}
          </div>
        </div>
      </header>

      <AiOffBanner aiEnabled={aiEnabled} />

      {showLogin && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <form onSubmit={handleLoginSubmit} className="w-full max-w-sm space-y-3 rounded border border-line bg-white p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-ink">Sign In with Credentials</h2>
              <button
                type="button"
                onClick={() => setShowLogin(false)}
                className="text-xs text-muted underline"
              >
                Close
              </button>
            </div>
            <p className="text-[11px] text-muted">Demo password for seeded accounts: <code className="font-mono">hakili2026</code></p>
            {loginErr && (
              <div className="rounded border border-red-700 bg-red-50 p-2 text-xs text-red-900">{loginErr}</div>
            )}
            <div>
              <label className="block text-xs font-medium text-muted">Username</label>
              <input
                value={loginUser}
                onChange={(e) => setLoginUser(e.target.value)}
                className="mt-1 w-full rounded border border-line px-2 py-1.5 text-xs"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-muted">Password</label>
              <input
                type="password"
                value={loginPass}
                onChange={(e) => setLoginPass(e.target.value)}
                className="mt-1 w-full rounded border border-line px-2 py-1.5 text-xs"
                required
              />
            </div>
            <button type="submit" className="w-full rounded border border-navy bg-navy px-3 py-1.5 text-xs font-medium text-white">
              Authenticate
            </button>
          </form>
        </div>
      )}

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-5">{children}</main>

      <footer className="border-t border-line bg-white px-4 py-3 text-center text-xs text-muted">
        {t("footer")}
      </footer>
    </div>
  );
}
