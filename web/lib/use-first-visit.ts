"use client";

import { useCallback, useEffect, useState } from "react";

// Versioned so a future redesign of the intro can re-trigger it for everyone.
const KEY = "senpai.intro.v1";

export type IntroState = "unknown" | "show" | "hide";

/**
 * First-visit gate for the landing intro. Resolves only on the client
 * (localStorage is unavailable during SSR); render nothing while "unknown".
 * Append `?intro` to the URL to force a replay (dev / live demos).
 */
export function useFirstVisit() {
  const [intro, setIntro] = useState<IntroState>("unknown");

  useEffect(() => {
    try {
      const force = new URLSearchParams(window.location.search).has("intro");
      setIntro(force || !localStorage.getItem(KEY) ? "show" : "hide");
    } catch {
      setIntro("hide");
    }
  }, []);

  const markSeen = useCallback(() => {
    try {
      localStorage.setItem(KEY, String(Date.now()));
    } catch {
      /* private mode — just hide for this session */
    }
    setIntro("hide");
  }, []);

  return { intro, markSeen };
}
