"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AudioLines,
  ArrowUpRight,
  Headphones,
  LogOut,
  Mic,
  Compass,
  Moon,
  PhoneOff,
  ShieldCheck,
  SkipForward,
  Sun,
  UserRound,
  ChartNoAxesCombined,
  Ban,
  Flag,
  Radio,
} from "lucide-react";
import {
  init,
  request,
  auth,
  googleLogin,
  signOut,
  message,
  language,
  type Account,
  type Config,
  type Call,
  type Suggestion,
} from "./api";
import { Voice } from "./call";
import { Editor } from "./profile";
import { Admin } from "./admin";

import {
  Quick,
  Settings,
  SearchStatus,
  ProfileBadge,
  defaults,
  type Choice,
} from "./quick";
const heights = [
  6, 10, 15, 9, 15, 26, 16, 25, 43, 26, 36, 49, 68, 45, 30, 54, 85, 55, 32, 18,
  33, 46, 63, 100, 70, 31, 54, 37, 25, 44, 20, 16, 23, 14, 11, 6,
];
function Wave() {
  return (
    <div className="wave" aria-hidden>
      {heights.map((h, i) => (
        <i
          key={i}
          style={{ height: h + "%", animationDelay: i * -0.17 + "s" }}
        />
      ))}
    </div>
  );
}
function Gate({
  cfg,
  onSigned,
  signup,
  back,
}: {
  cfg: Config;
  onSigned: () => Promise<void>;
  signup: boolean;
  back: () => void;
}) {
  const [register, toggle] = useState(signup);
  const [error, note] = useState("");
  const [pending, wait] = useState(false);
  return (
    <main className="gate">
      <div className="poster">
        <span className="eyebrow">
          <Radio size={17} /> 1:1 VOICE CHAT
        </span>
        <h1>
          Two voices.
          <br />
          <em>One moment.</em>
        </h1>
        <p>
          Meet someone who speaks your language. Start with the things you both
          love.
        </p>
        <Wave />
        <span className="inline">
          <ShieldCheck size={18} /> Adults only · Two-way consent
        </span>
      </div>
      <form
        className="panel editor"
        onSubmit={async (e) => {
          e.preventDefault();
          if (!cfg.email) return;
          wait(true);
          note("");
          const d = new FormData(e.currentTarget);
          try {
            await auth(
              String(d.get("email")),
              String(d.get("password")),
              register,
            );
            await onSigned();
          } catch (e) {
            note(message(e));
          } finally {
            wait(false);
          }
        }}
      >
        <div className="mark">
          <Headphones />
        </div>
        <h2>{register ? "Join VibeTalk" : "Welcome back"}</h2>
        <p>
          {register
            ? "Create your account to continue beyond five guest searches."
            : "Sign in to find a conversation."}
        </p>
        {cfg.google && (
          <button
            type="button"
            className="primary"
            disabled={pending}
            onClick={async () => {
              wait(true);
              note("");
              try {
                await googleLogin();
              } catch (e) {
                note(message(e));
                wait(false);
              }
            }}
          >
            Continue with Google <ArrowUpRight size={18} />
          </button>
        )}
        {error && <p role="alert">{error}</p>}
        {cfg.email && (
          <>
            <label>
              Email
              <input
                name="email"
                type="email"
                autoComplete="email"
                required
                placeholder="you@example.com"
              />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                minLength={10}
                maxLength={120}
                autoComplete={register ? "new-password" : "current-password"}
                required
                placeholder="10 or more characters"
              />
            </label>
            <button disabled={pending} className="primary">
              {pending ? "Please wait…" : register ? "Register" : "Sign in"}
              <ArrowUpRight size={18} />
            </button>
            <button
              type="button"
              className="link"
              onClick={() => {
                toggle(!register);
                note("");
              }}
            >
              {register ? "Already a member? Sign in" : "Create an account"}
            </button>
          </>
        )}
        <button type="button" className="link" onClick={back}>
          Back
        </button>
      </form>
    </main>
  );
}

export default function Page() {
  const [dark, theme] = useState(true);
  const [cfg, config] = useState<Config>();
  const [user, set] = useState<Account>();
  const [tab, view] = useState("Talk");
  const [call, display] = useState<Call>({ state: "idle" });
  const [last, remember] = useState<Call>();
  const [suggestions, list] = useState<Suggestion[]>();
  const [error, note] = useState("");
  const [pending, busy] = useState(false);
  const [loaded, ready] = useState(false);
  const [gate, open] = useState<"signup" | "signin" | null>(null);
  const [draft, choose] = useState<Choice>();
  const generation = useRef(0);
  const connected = useRef(false);
  const markConnected = useCallback(() => {
    connected.current = true;
  }, []);
  const refresh = useCallback(async () => {
    const u = await request<Account>("/me");
    set(u);
    view("Talk");
    choose(undefined);
    open(null);
    if (u.adult && !u.suspended && u.profile)
      display(await request<Call>("/queue/poll", "POST"));
  }, []);
  useEffect(() => {
    init()
      .then(async ({ cfg, session }) => {
        config(cfg);
        if (session || localStorage.getItem("vt-guest")) {
          try {
            await refresh();
          } catch (e) {
            if ((e as { status?: number }).status !== 401) throw e;
            sessionStorage.removeItem("vt");
            localStorage.removeItem("vt-guest");
          }
        }
      })
      .catch(() =>
        note(
          "Can’t reach VibeTalk right now. Check your connection and try again.",
        ),
      )
      .finally(() => ready(true));
  }, [refresh]);
  const { state, id } = call;
  const transition = useCallback(
    (next: Call) => {
      if (next.state === "idle" && call.state === "live" && connected.current) {
        remember(call);
        connected.current = false;
      }
      display(next);
    },
    [call],
  );
  useEffect(() => {
    if (state === "idle" || pending) return;
    let canceled = false;
    const timer = setTimeout(
      () => {
        const issued = generation.current;
        request<Call>("/queue/poll", "POST")
          .then((result) => {
            if (!canceled && issued === generation.current) {
              note("");
              transition(result);
            }
          })
          .catch((e) => {
            if (!canceled) {
              note(message(e));
              if (e.status === 401 || e.status === 403) {
                display({ state: "idle" });
                if (e.status === 401) {
                  set(undefined);
                  open("signin");
                } else
                  set((prev) => (prev ? { ...prev, suspended: true } : prev));
              } else display({ ...call });
            }
          });
      },
      state === "live" ? 3700 : 1900,
    );
    return () => {
      canceled = true;
      clearTimeout(timer);
    };
  }, [state, call, pending, transition]);
  async function act(f: () => Promise<void>) {
    generation.current++;
    note("");
    busy(true);
    try {
      await f();
    } catch (e) {
      if ((e as { status?: number }).status === 402) open("signup");
      note(message(e));
    } finally {
      busy(false);
    }
  }
  async function guest(destination = "Edit") {
    const u = await request<Account>("/guest", "POST");
    localStorage.setItem("vt-guest", "1");
    set(u);
    view(destination);
    if (u.adult && !u.suspended && u.profile) {
      const current = await request<Call>("/queue/poll", "POST");
      if (current.state !== "idle") view("Talk");
      display(current);
    }
  }
  async function start() {
    if (user?.guest && user.remaining === 0) {
      open("signup");
      return;
    }
    if (!navigator.mediaDevices)
      throw Error("Use HTTPS or localhost to enable your microphone.");
    const stream = await navigator.mediaDevices
      .getUserMedia({ audio: true })
      .catch((err: DOMException) => {
        if (err.name === "NotAllowedError")
          throw Error(
            "Microphone access is off. Allow it in this site’s browser settings, then start your search again.",
          );
        if (err.name === "NotFoundError")
          throw Error("Connect a microphone, then start your search again.");
        throw Error(
          "Couldn’t open your microphone. Close any other app using it and try again.",
        );
      });
    stream.getTracks().forEach((track) => track.stop());
    await saveChoices();
    remember(undefined);
    list(undefined);
    connected.current = false;
    transition(await request<Call>("/queue/join", "POST"));
    if (user?.guest) set(await request<Account>("/me"));
  }
  function answer(action: string, target = id) {
    const reason =
      action === "report"
        ? window.prompt(
            "Describe the issue for review. Reporting also prevents future matches.",
          )
        : "";
    if (reason === null) return;
    void act(async () => {
      const next = await request<Call>("/calls/" + target, "POST", {
        action,
        reason,
      });
      if (action === "block" || action === "report") {
        display(next);
        remember(undefined);
        note(action === "block" ? "User blocked." : "Report submitted.");
      } else transition(next);
    });
  }
  const choice = draft ?? defaults(user);
  async function saveChoices() {
    if (draft && user?.profile) {
      const updated = await request<Account>("/preferences", "PATCH", draft);
      set(updated);
      choose(undefined);
    }
  }
  function edit(country = false) {
    const dest = country ? "Country" : "Edit";
    if (!user) void act(() => guest(dest));
    else if (user.profile && draft)
      void act(async () => {
        await saveChoices();
        view(dest);
      });
    else view(dest);
  }
  function enter() {
    if (!user?.profile) return edit();
    void act(start);
  }
  function discover() {
    list(undefined);
    view("Discover");
    if (user?.profile && user.adult && !user.suspended) {
      void act(async () => {
        await saveChoices();
        list(await request<Suggestion[]>("/queue/recommend", "POST"));
      });
    }
  }
  const free = state === "idle";
  const p = user?.profile;
  return (
    <div data-theme={dark ? "dark" : "light"} className="shell">
      <header>
        <div className="brand">
          <div className="mark">
            <AudioLines size={25} />
          </div>
          VibeTalk
        </div>
        {!gate && (
          <nav>
            {[
              ["Talk", Mic] as const,
              ["Discover", Compass] as const,
              ["Profile", UserRound] as const,
              ...(user?.admin
                ? [["Insights", ChartNoAxesCombined] as const]
                : []),
            ].map(([name, Icon]) => (
              <button
                key={String(name)}
                disabled={!free || pending}
                aria-pressed={
                  tab === name ||
                  (name === "Profile" && ["Country", "Edit"].includes(tab))
                }
                onClick={() => {
                  note("");
                  if (name === "Discover") discover();
                  else view(String(name));
                }}
              >
                <Icon size={17} />
                {String(name)}
              </button>
            ))}
          </nav>
        )}
        <div className="inline">
          <button aria-label="Toggle theme" onClick={() => theme(!dark)}>
            {dark ? <Sun /> : <Moon />}
          </button>
          {!gate &&
            (user && !user.guest ? (
              <button
                disabled={!free || pending}
                onClick={() =>
                  act(async () => {
                    await signOut();
                    localStorage.removeItem("vt-guest");
                    set(undefined);
                    choose(undefined);
                    view("Talk");
                    remember(undefined);
                    list(undefined);
                  })
                }
                aria-label="Sign out"
              >
                <LogOut />
              </button>
            ) : (
              <button
                disabled={!free || pending}
                className="signin"
                onClick={() => open(user ? "signup" : "signin")}
              >
                Sign in / Sign up
              </button>
            ))}
        </div>
      </header>
      {error && (
        <div className="notice" role="alert">
          {error}
        </div>
      )}
      {!loaded ? (
        <main className="loading">Connecting…</main>
      ) : !cfg ? (
        <main>
          <button onClick={() => location.reload()}>Reconnect</button>
        </main>
      ) : gate ? (
        <Gate
          cfg={cfg}
          signup={gate === "signup"}
          onSigned={async () => {
            await refresh();
            localStorage.removeItem("vt-guest");
            remember(undefined);
            list(undefined);
            note("");
          }}
          back={() => open(null)}
        />
      ) : (
        <main className={tab === "Insights" ? "" : "hub"}>
          {tab === "Profile" ? (
            <Settings
              user={user}
              dark={dark}
              theme={() => theme(!dark)}
              edit={edit}
              signup={() => open("signup")}
            />
          ) : (tab === "Edit" || tab === "Country") && user ? (
            <Editor
              account={user}
              initial={choice}
              focusCountry={tab === "Country"}
              languages={cfg.languages}
              countries={cfg.countries}
              onSave={(u) => {
                set(u);
                choose(undefined);
                view("Talk");
                list(undefined);
                window.scrollTo(0, 0);
              }}
            />
          ) : tab === "Insights" && user?.admin ? (
            <Admin />
          ) : user?.suspended ? (
            <div className="panel">This account is suspended.</div>
          ) : tab === "Discover" ? (
            <section className="panel editor">
              <h2>Online suggestions</h2>
              <p>
                People in the queue who fit your filters. Matches require mutual
                acceptance.
              </p>
              {!user?.profile ? (
                <button onClick={() => edit()}>Set up profile</button>
              ) : (
                <>
                  {suggestions?.length === 0 && (
                    <p>No compatible people in the queue right now.</p>
                  )}
                  {suggestions?.map((s, i) => (
                    <div className="row" key={i}>
                      <strong>{s.name}</strong>
                      <span>
                        {language(s.lang)} · {s.shared.join(", ")}
                      </span>
                    </div>
                  ))}
                  <button disabled={pending} onClick={discover}>
                    Refresh suggestions
                  </button>
                </>
              )}
              <button className="primary" onClick={() => view("Talk")}>
                Back to search
              </button>
            </section>
          ) : free ? (
            <div className="lobby">
              <div>
                <Quick
                  voice={cfg.voice}
                  user={user}
                  countries={cfg.countries}
                  choice={choice}
                  choose={choose}
                  run={enter}
                  signup={() => open("signup")}
                  pending={pending}
                  edit={() => edit()}
                  discover={discover}
                />
              </div>
              <aside>
                {free && last && (
                  <section className="panel">
                    <h3>Call with {last.name}</h3>
                    {last.feedback && (
                      <form
                        className="editor"
                        onSubmit={(e) => {
                          e.preventDefault();
                          const d = new FormData(e.currentTarget);
                          void act(async () => {
                            await request(
                              "/calls/" + last.id + "/feedback",
                              "POST",
                              {
                                rating: Number(d.get("rating")),
                                positive: d.get("positive") === "yes",
                              },
                            );
                            remember(undefined);
                            note("Feedback saved.");
                          });
                        }}
                      >
                        <label>
                          Rating
                          <select name="rating" required defaultValue="">
                            <option value="" disabled>
                              Choose a rating
                            </option>
                            {[5, 4, 3, 2, 1].map((n) => (
                              <option key={n}>{n}</option>
                            ))}
                          </select>
                        </label>
                        <label>
                          Positive conversation?
                          <select name="positive" required defaultValue="">
                            <option value="" disabled>
                              Select
                            </option>
                            <option value="yes">Yes</option>
                            <option value="no">No</option>
                          </select>
                        </label>
                        <button>Send feedback</button>
                      </form>
                    )}
                    <div className="actions">
                      <button onClick={() => answer("block", last.id)}>
                        Block
                      </button>
                      <button onClick={() => answer("report", last.id)}>
                        Report
                      </button>
                      <button onClick={() => remember(undefined)}>
                        Dismiss
                      </button>
                    </div>
                  </section>
                )}

                <ProfileBadge user={user} />
              </aside>
            </div>
          ) : (
            p &&
            user && (
              <div className="active-call">
                <section
                  className={
                    state === "waiting"
                      ? "panel stage searching"
                      : "panel stage"
                  }
                >
                  <div className="eyebrow">
                    <Radio size={17} />{" "}
                    {state === "waiting"
                      ? "SEARCHING"
                      : state === "offer"
                        ? "MATCH FOUND"
                        : state === "live"
                          ? "PRIVATE CALL"
                          : "VOICE LOUNGE"}
                  </div>
                  <Wave />
                  <h1>
                    {free
                      ? "Ready to talk?"
                      : state === "waiting"
                        ? "Finding your match…"
                        : call.name}
                  </h1>
                  {state === "waiting" ? (
                    <SearchStatus
                      call={call}
                      profile={p}
                      pending={pending}
                      onChange={() =>
                        void act(async () => {
                          transition(
                            await request<Call>("/queue/filters", "POST", {
                              search_id: call.search_id,
                              wide: !call.wide,
                            }),
                          );
                        })
                      }
                    />
                  ) : (
                    <p>{call.lang && language(call.lang)}</p>
                  )}
                  {user.guest && (
                    <small>{user.remaining} of 5 guest searches left</small>
                  )}

                  {state === "waiting" && (
                    <button
                      disabled={pending}
                      onClick={() =>
                        act(async () =>
                          transition(
                            await request<Call>("/queue/leave", "POST"),
                          ),
                        )
                      }
                    >
                      Leave queue
                    </button>
                  )}
                  {state === "offer" && (
                    <div className="actions">
                      <button
                        disabled={pending || call.accepted}
                        className="primary"
                        onClick={() => answer("accept")}
                      >
                        {call.accepted ? "Waiting for acceptance" : "Accept"} ·{" "}
                        {call.expires}s
                      </button>
                      <button disabled={pending} onClick={() => answer("skip")}>
                        <SkipForward />
                        Skip
                      </button>
                    </div>
                  )}
                  {state === "live" && id && (
                    <>
                      <Voice key={id} id={id} onConnected={markConnected} />
                      <button className="danger" onClick={() => answer("end")}>
                        <PhoneOff />
                        End call
                      </button>
                    </>
                  )}
                  {id && (
                    <div className="actions">
                      <button onClick={() => answer("block")}>
                        <Ban />
                        Block
                      </button>
                      <button onClick={() => answer("report")}>
                        <Flag />
                        Report
                      </button>
                    </div>
                  )}
                  <small className="inline">
                    <ShieldCheck size={17} />
                    No recording · Both people must accept
                  </small>
                </section>
              </div>
            )
          )}
        </main>
      )}
    </div>
  );
}
