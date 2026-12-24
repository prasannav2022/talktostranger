import { createClient, type SupabaseClient } from "@supabase/supabase-js";
export type Config = {
  local: boolean;
  voice: boolean;
  google: boolean;
  email: boolean;
  url: string;
  anon: string;
  languages: string[];
  countries: string[];
};
export type Profile = {
  name: string;
  country?: string;
  countries?: string[];
  languages: string[];
  interests: string[];
  preferred: string[];
  topics: string[];
  bio: string;
  gender: string;
  genders: string[];
  birthday: string;
  minimum: number;
  maximum: number;
  age_bands?: string[];
  required: string;
  semantic_consent: boolean;
  feedback_consent: boolean;
  allow_relax: boolean;
};
export type Account = {
  profile: Profile | null;
  id: string;
  admin: boolean;
  adult: boolean;
  suspended: boolean;
  guest: boolean;
  remaining: number | null;
};
export type Call = {
  state: "idle" | "waiting" | "offer" | "live";
  id?: string;
  name?: string;
  lang?: string;
  wait?: number;
  search_id?: string;
  wide?: boolean;
  others_waiting?: number;
  required_overlap?: number;
  accepted?: boolean;
  feedback?: boolean;
  expires?: number;
};
export type Suggestion = { name: string; lang: string; shared: string[] };

let supa: SupabaseClient | undefined;
export async function request<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const token =
    path === "/config"
      ? null
      : supa
        ? (await supa.auth.getSession()).data.session?.access_token
        : sessionStorage.getItem("vt");
  const res = await fetch("/api" + path, {
    method,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      "X-VibeTalk": "1",
      ...(path === "/me" && sessionStorage.getItem("vt-upgrade")
        ? { "X-Upgrade-Guest": "1" }
        : {}),
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const result = await res.json().catch(() => null);
  if (!res.ok)
    throw Object.assign(
      Error(result?.detail || "Service unavailable. Try again."),
      { status: res.status },
    );
  if (path === "/me" && token) sessionStorage.removeItem("vt-upgrade");
  return result;
}
export async function init() {
  const cfg = await request<Config>("/config");
  if (!cfg.local) {
    if (!cfg.url || !cfg.anon) throw Error("Supabase is not configured.");
    supa ??= createClient(cfg.url, cfg.anon, { auth: { flowType: "pkce" } });
  }
  return {
    cfg,
    session: Boolean(
      supa
        ? (await supa.auth.getSession()).data.session
        : sessionStorage.getItem("vt"),
    ),
  };
}
export async function googleLogin() {
  if (!supa) throw Error("Google sign-in isn’t configured.");
  const { data, error } = await supa.auth.signInWithOAuth({
    provider: "google",
    options: {
      redirectTo: window.location.origin + "/",
      skipBrowserRedirect: true,
    },
  });
  if (error || !data.url) throw error || Error("Can’t start sign-in.");
  if (localStorage.getItem("vt-guest"))
    sessionStorage.setItem("vt-upgrade", "1");
  window.location.assign(data.url);
}
export async function auth(email: string, password: string, register: boolean) {
  if (supa) {
    const { error, data } = register
      ? await supa.auth.signUp({ email, password })
      : await supa.auth.signInWithPassword({ email, password });
    if (error) throw error;
    if (register) sessionStorage.setItem("vt-upgrade", "1");
    if (!data.session) throw Error("Confirm your email, then sign in here.");
  } else {
    const data = await request<{ token: string }>("/local", "POST", {
      email,
      password,
      action: register ? "register" : "login",
    });
    sessionStorage.setItem("vt", data.token);
  }
}
export async function signOut() {
  if (supa) await supa.auth.signOut();
  else await request("/logout", "POST");
  sessionStorage.removeItem("vt");
}
export const language = (code: string) =>
  new Intl.DisplayNames(["en"], { type: "language" }).of(code) || code;
export const message = (e: unknown) =>
  e instanceof Error ? e.message : "Please try again.";
