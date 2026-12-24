import { useState, useEffect } from "react";
import {
  CircleUserRound,
  ChevronRight,
  Sun,
  Moon,
  SlidersHorizontal,
  ShieldCheck,
  UserRound,
  Star,
  Headphones,
  ArrowRight,
  Mic,
  Compass,
  Globe2,
  Volume2,
} from "lucide-react";
import {
  type Account,
  type Call,
  type Profile,
  request,
  message,
  language,
} from "./api";
import { countryName, CountryOptions } from "./country";
import { SafetyGuide, VoiceArt } from "./guide";

export type Choice = {
  genders: string[];
  age_bands: string[];
  countries: string[];
};
export function defaults(u?: Account): Choice {
  const p = u?.profile;
  return {
    genders: p?.genders ?? [],
    age_bands: p?.age_bands ?? [],
    countries: p?.countries ?? [],
  };
}
export function Quick({
  voice = true,
  user,
  countries,
  run,
  pending,
  edit,
  signup,
  choice,
  choose,
  discover,
}: {
  voice?: boolean;
  user?: Account;
  countries: string[];
  run: () => void;
  pending: boolean;
  edit: () => void;
  signup: () => void;
  choice: Choice;
  choose: (c: Choice) => void;
  discover: () => void;
}) {
  const [count, set] = useState<number>();
  const p = user?.profile;
  const exhausted = user?.guest && user.remaining === 0;
  useEffect(() => {
    let mounted = true;
    const check = () =>
      request<{ online: number }>("/availability")
        .then((d) => {
          if (mounted) set(d.online);
        })
        .catch(() => {
          if (mounted) set(undefined);
        });
    void check();
    const timer = setInterval(check, 10000);
    return () => {
      mounted = false;
      clearInterval(timer);
    };
  }, []);
  return (
    <>
      <div className="modes">
        <button
          aria-pressed="true"
          onClick={() => document.getElementById("search")?.focus()}
        >
          <Mic />
          Voice chat
        </button>
        <button disabled={pending} onClick={discover}>
          <Compass />
          Discover
        </button>
        <button disabled={pending} onClick={edit}>
          <SlidersHorizontal />
          Filters
        </button>
      </div>
      <section className="panel quick">
        <div className="row">
          <h2>Search preferences</h2>
          <span
            className="presence"
            data-available={Boolean(count)}
            title="People actively searching across all countries"
          >
            <i />
            In queue <strong>{count ?? "—"}</strong>
          </span>
        </div>
        {count !== undefined && count > 0 && (
          <small className="empty-queue">
            This includes everyone searching. Both people’s filters must match.
          </small>
        )}
        {count === 0 && (
          <small className="empty-queue">
            Nobody else is searching yet. Start a search to be first in line.
          </small>
        )}
        <label>
          Partner country
          <div className="select-wrap">
            <Globe2 />
            <select
              value={
                choice.countries.length > 1
                  ? "saved"
                  : (choice.countries[0] ?? "")
              }
              onChange={(e) =>
                choose({
                  ...choice,
                  countries: e.target.value ? [e.target.value] : [],
                })
              }
            >
              <option value="">Any country</option>
              {choice.countries.length > 1 && (
                <option value="saved" disabled>
                  {choice.countries.map(countryName).join(", ")}
                </option>
              )}
              <CountryOptions countries={countries} />
            </select>
          </div>
        </label>
        <fieldset>
          <legend>Partner’s gender</legend>
          <div className="pills">
            {[
              ["", "Any"],
              ["man", "Male"],
              ["woman", "Female"],
            ].map(([value, label]) => (
              <button
                key={label}
                aria-pressed={
                  value
                    ? choice.genders.includes(value)
                    : !choice.genders.length
                }
                onClick={() =>
                  choose({ ...choice, genders: value ? [value] : [] })
                }
              >
                {label}
              </button>
            ))}
          </div>
          {choice.genders.some((g) => g !== "man" && g !== "woman") && (
            <small>
              Also selected ·{" "}
              {choice.genders
                .filter((g) => g !== "man" && g !== "woman")
                .join(", ")}
            </small>
          )}
        </fieldset>
        <fieldset>
          <legend>
            Partner’s age <span>Select multiple</span>
          </legend>
          <div className="pills">
            {["18-24", "25-32", "33+"].map((band) => (
              <button
                key={band}
                aria-pressed={choice.age_bands.includes(band)}
                onClick={() =>
                  choose({
                    ...choice,
                    age_bands: choice.age_bands.includes(band)
                      ? choice.age_bands.filter((b) => b !== band)
                      : [...choice.age_bands, band],
                  })
                }
              >
                {band.replace("-", "–")}
              </button>
            ))}
          </div>
          <small>
            {p && (p.minimum !== 18 || p.maximum !== 110)
              ? "Within your " + p.minimum + "–" + p.maximum + " age limit. "
              : ""}
            {!choice.age_bands.length ? "All adult ages selected." : ""}
          </small>
        </fieldset>
        <button
          className="primary"
          disabled={pending || (!voice && !exhausted)}
          id="search"
          onClick={exhausted ? signup : run}
        >
          {exhausted
            ? "Sign up to continue"
            : voice
              ? "Start search"
              : "Voice calls offline"}
          <ArrowRight />
        </button>
        {!voice && (
          <small className="center" role="status">
            Voice setup is pending. You can edit your profile without using a
            search.
          </small>
        )}
        {(!user || user.guest) && (
          <small className="center">
            {user?.remaining ?? 5} of 5 guest searches left · Sign up for more
          </small>
        )}
      </section>
      <div className="safe">
        <ShieldCheck />
        18+ only · Mutual acceptance · No recording
      </div>
      <SafetyGuide />
    </>
  );
}

export function SearchStatus({
  call,
  profile,
  pending,
  onChange,
}: {
  call: Call;
  profile: Profile;
  pending: boolean;
  onChange: () => void;
}) {
  const filters = [
    ...(profile.age_bands?.length && profile.age_bands.length < 3
      ? [profile.age_bands.map((b) => b.replace("-", "–")).join(" or ")]
      : []),
    ...(profile.genders.length && profile.genders.length < 4
      ? [
          profile.genders
            .map(
              (g) =>
                ({
                  man: "Male",
                  woman: "Female",
                  private: "Undisclosed",
                  nonbinary: "Nonbinary",
                })[g],
            )
            .join(" or "),
        ]
      : []),
    ...(profile.countries ?? []).map(countryName),
  ];
  const others = call.others_waiting ?? 0;
  return (
    <div className="search-status">
      <div className="queue-info">
        <span>{call.wait}s waiting</span>
        <span>
          {others === 1
            ? "1 other person in queue"
            : others + " others in queue"}
        </span>
      </div>
      <p role="status">
        {others
          ? "No mutual match yet. Both people’s filters must allow the pairing."
          : "You’re first in line. We’ll keep looking as people join."}
      </p>
      {filters.length > 0 && (
        <div className="search-adjust">
          <strong>
            {call.wide ? "Quick filters paused" : "Partner filters"}
          </strong>
          <div className="tags">
            {filters.map((f, i) => (
              <span key={i}>{f}</span>
            ))}
          </div>
          <small>
            {call.wide
              ? "Your saved filters will return on your next search."
              : "Allow any country, gender and age band for this search only. Your age limits and language rules still apply."}
          </small>
          <button
            className={call.wide ? "" : "primary"}
            disabled={pending || !call.search_id}
            onClick={onChange}
          >
            {call.wide ? "Restore my filters" : "Widen this search"}
          </button>
          <small>No extra guest search used</small>
        </div>
      )}
      <small>
        Age {profile.minimum}–{profile.maximum} ·{" "}
        {profile.required
          ? language(profile.required)
          : profile.languages.map(language).join(" or ")}
        {!!profile.preferred.length &&
          !!call.required_overlap &&
          " · " +
            Math.round(100 * call.required_overlap) +
            "% topic overlap required"}
      </small>
    </div>
  );
}

export function Settings({
  user,
  dark,
  theme,
  edit,
  signup,
}: {
  user?: Account;
  dark: boolean;
  theme: () => void;
  edit: (country?: boolean) => void;
  signup: () => void;
}) {
  const [show, set] = useState("");
  const [score, rate] = useState("");
  async function rating() {
    if (!user)
      return rate("Complete your profile and join a call to receive ratings.");
    try {
      const data = await request<{ votes: number; average: string | null }>(
        "/rating",
      );
      rate(
        data.votes
          ? data.average + " / 5 from " + data.votes + " ratings"
          : "No ratings yet. Ratings are optional after connected calls.",
      );
    } catch (e) {
      rate(message(e));
    }
  }
  const toggle = (name: string) => set(show === name ? "" : name);
  return (
    <div className="settings">
      <section className="panel identity">
        <CircleUserRound size={54} strokeWidth={1.4} />
        <h2>{user?.profile?.name || "Guest profile"}</h2>
        {(!user || user.guest) && (
          <button className="primary" onClick={signup}>
            Sign in / Sign up
          </button>
        )}
      </section>
      <section className="panel menu">
        <button onClick={() => edit()}>
          <UserRound />
          About you
          <ChevronRight />
        </button>
        <button onClick={() => edit(true)}>
          <Globe2 />
          Country
          <span>{countryName(user?.profile?.country)}</span>
          <ChevronRight />
        </button>
        <button onClick={theme}>
          {dark ? <Sun /> : <Moon />}Toggle theme
          <span>{dark ? "Dark" : "Light"}</span>
          <ChevronRight />
        </button>
      </section>
      <section className="panel menu">
        <button
          onClick={() => {
            toggle("rating");
            void rating();
          }}
        >
          <Star />
          Rating
          <ChevronRight />
        </button>
        {show === "rating" && <p>{score || "Loading…"}</p>}
        <button onClick={() => toggle("sound")}>
          <Volume2 />
          Sound
          <ChevronRight />
        </button>
        {show === "sound" && (
          <p>
            Microphone access starts when you search. During a call, use Mute or
            Enable sound. Supported browsers also offer an output selector.
          </p>
        )}
        <button onClick={() => toggle("safety")}>
          <ShieldCheck />
          Privacy & safety
          <ChevronRight />
        </button>
        {show === "safety" && (
          <p>
            Both people must accept. You can block or report a match at any time
            during the call. Adjust AI and feedback permissions under About you.
            Audio is never recorded or analyzed.
          </p>
        )}
        <button onClick={() => toggle("faq")}>
          <Headphones />
          How it works
          <ChevronRight />
        </button>
        {show === "faq" && (
          <p>
            Save your profile, then start a voice search. A new queue entry
            counts once. You get five guest searches. Polling, refreshing and
            accepting a match are free.
          </p>
        )}
      </section>
      <SafetyGuide />
    </div>
  );
}
export function ProfileBadge({ user }: { user?: Account }) {
  return (
    <div className="badge">
      <VoiceArt />
      <h1>
        {user?.profile ? (
          <>Hi, {user.profile.name}.</>
        ) : (
          <>
            Meet someone <em>new.</em>
          </>
        )}
      </h1>
      <p>
        {user?.profile
          ? user.profile.country
            ? "Your country · " + countryName(user.profile.country)
            : "Your country is private"
          : "Choose who you’d like to meet. We’ll look for someone online who shares a language with you."}
      </p>
      {user?.profile && (
        <div className="tags">
          {user.profile.interests.map((t) => (
            <span key={t}>{t}</span>
          ))}
        </div>
      )}
    </div>
  );
}
