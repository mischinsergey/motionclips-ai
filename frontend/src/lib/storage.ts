import type { TokenPair } from "./types";

const TOKEN_KEY = "motionclips.tokens";
const LOCALE_KEY = "motionclips.locale";
const REFERRAL_KEY = "motionclips.ref";

export function readTokens(): TokenPair | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(TOKEN_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as TokenPair;
  } catch {
    window.localStorage.removeItem(TOKEN_KEY);
    return null;
  }
}

export function writeTokens(tokens: TokenPair | null): void {
  if (typeof window === "undefined") return;
  if (tokens) window.localStorage.setItem(TOKEN_KEY, JSON.stringify(tokens));
  else window.localStorage.removeItem(TOKEN_KEY);
}

export function readLocale(): "en" | "ru" | null {
  if (typeof window === "undefined") return null;
  const value = window.localStorage.getItem(LOCALE_KEY);
  return value === "en" || value === "ru" ? value : null;
}

export function writeLocale(locale: "en" | "ru"): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(LOCALE_KEY, locale);
}

/** Код пригласившего из ссылки ?ref=: хранится до регистрации. */
export function readReferral(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(REFERRAL_KEY);
}

export function writeReferral(code: string | null): void {
  if (typeof window === "undefined") return;
  if (code) window.localStorage.setItem(REFERRAL_KEY, code.slice(0, 32));
  else window.localStorage.removeItem(REFERRAL_KEY);
}

/** Запоминает ?ref= из адресной строки, если он есть. */
export function captureReferral(): void {
  if (typeof window === "undefined") return;
  const code = new URLSearchParams(window.location.search).get("ref");
  if (code) writeReferral(code);
}
