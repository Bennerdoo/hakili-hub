import React, { useState } from "react";
import { AiOffBanner } from "../ui/AiOffBanner";
import { useAuth } from "./auth";
import { useI18n } from "./i18n";

export type PortalRoute = "/workbench" | "/mwananchi" | "/advocate" | "/oversight";

interface Props {
  activeRoute: PortalRoute;
  onNavigate: (route: PortalRoute) => void;
  children: React.ReactNode;
}

export function AppShell({ activeRoute, onNavigate, children }: Props) {
  const { user, demoUsers, aiEnabled, switchUser, toggleAi, resetSeed } = useAuth();
  const { lang, setLang, t } = useI18n();
  const [busy, setBusy] = useState(false);

  const navItems: { route: PortalRoute; label: string }[] = [
    { route: "/workbench", label: t("workbench") },
    { route: "/mwananchi", label: t("mwananchi") },
    { route: "/advocate", label: t("advocate") },
    { route: "/oversight", label: t("oversight") },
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

  return (
    <div className="flex min-h-screen flex-col bg-paper text-ink">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-6">
            <span className="text-base font-bold tracking-tight text-navy">{t("appTitle")}</span>
            <nav className="flex flex-wrap gap-1" aria-label="Primary portals">
              {navItems.map((item) => {
                const active = activeRoute === item.route;
                return (
                  <button
                    key={item.route}
                    type="button"
                    onClick={() => onNavigate(item.route)}
                    className={`border px-3 py-1.5 text-sm font-medium ${
                      active
                        ? "border-navy bg-navy text-white"
                        : "border-transparent bg-transparent text-gray-700 hover:border-line hover:bg-gray-50"
                    }`}
                  >
                    {item.label}
                  </button>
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
                className="border border-line bg-white px-2 py-1 text-xs text-ink"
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
              onClick={() => setLang(lang === "en" ? "sw" : "en")}
              className="border border-line bg-white px-2 py-1 font-medium text-ink hover:bg-gray-50"
            >
              {lang === "en" ? "EN / SW" : "SW / EN"}
            </button>

            {canControlSystem && (
              <>
                <button
                  type="button"
                  onClick={() => toggleAi(!aiEnabled)}
                  className={`border px-2 py-1 font-medium ${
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
                  className="border border-line bg-white px-2 py-1 font-medium text-ink hover:bg-gray-50 disabled:opacity-50"
                >
                  {busy ? "Resetting..." : t("resetSeed")}
                </button>
              </>
            )}
          </div>
        </div>
      </header>

      <AiOffBanner aiEnabled={aiEnabled} />

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-5">{children}</main>

      <footer className="border-t border-line bg-white px-4 py-3 text-center text-xs text-muted">
        {t("footer")}
      </footer>
    </div>
  );
}
