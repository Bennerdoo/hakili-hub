import React, { createContext, useContext, useState } from "react";

export type Lang = "en" | "sw";

const DICT: Record<Lang, Record<string, string>> = {
  en: {
    appTitle: "Hakili-hub",
    workbench: "Officer Workbench",
    mwananchi: "Mwananchi Portal",
    advocate: "Advocate Portal",
    oversight: "Oversight View",
    aiOn: "AI: ON",
    aiOff: "AI: OFF",
    resetSeed: "Reset Demo Seed",
    roleLabel: "Active User:",
    footer:
      "Hakili-hub — Independent prototype using synthetic data only. Not affiliated with the Advocates Complaints Commission or any government agency.",
  },
  sw: {
    appTitle: "Hakili-hub",
    workbench: "Dawati la Afisa",
    mwananchi: "Tovuti ya Mwananchi",
    advocate: "Tovuti ya Wakili",
    oversight: "Usimamizi",
    aiOn: "AI: IMEWASHWA",
    aiOff: "AI: IMEZIMWA",
    resetSeed: "Rejesha Data ya Mfano",
    roleLabel: "Mtumiaji:",
    footer:
      "Hakili-hub — Mfumo wa majaribio unaotumia data bandia pekee. Hauhusiani na Tume ya Malalamiko ya Mawakili au shirika lolote la serikali.",
  },
};

interface I18nCtx {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (k: string) => string;
}

const Context = createContext<I18nCtx>({
  lang: "en",
  setLang: () => undefined,
  t: (k) => k,
});

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLang] = useState<Lang>("en");
  const t = (k: string) => DICT[lang][k] ?? k;
  return <Context.Provider value={{ lang, setLang, t }}>{children}</Context.Provider>;
}

export function useI18n() {
  return useContext(Context);
}
