import { useState, useEffect } from "react";
import { type Profile, type Account, language, request, message } from "./api";
import { Check, LockKeyhole } from "lucide-react";
import { CountryOptions } from "./country";
const tags = (s: FormDataEntryValue | null) =>
  String(s ?? "")
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean);
export function Editor({
  account,
  languages,
  countries,
  onSave,
  initial,
  focusCountry,
}: {
  account: Account;
  languages: string[];
  countries: string[];
  onSave: (x: Account) => void;
  initial?: Pick<Profile, "genders" | "age_bands" | "countries">;
  focusCountry?: boolean;
}) {
  const p = account.profile;
  const [langs, set] = useState(p?.languages ?? ["en"]);
  const [saving, busy] = useState(false);
  const [error, note] = useState("");
  useEffect(() => {
    if (focusCountry) document.getElementById("your-country")?.focus();
  }, [focusCountry]);
  return (
    <form
      className="panel editor"
      onSubmit={async (e) => {
        e.preventDefault();
        const d = new FormData(e.currentTarget);
        const fields = Object.fromEntries(d);
        const data = {
          ...fields,
          age_bands: p?.age_bands ?? initial?.age_bands ?? [],
          countries: p?.countries ?? initial?.countries ?? [],
          languages: langs,
          interests: tags(d.get("interests")),
          topics: tags(d.get("topics")),
          preferred: tags(d.get("preferred")),
          genders: d.getAll("genders"),
          minimum: Number(fields.minimum),
          maximum: Number(fields.maximum),
          allow_relax: d.has("allow_relax"),
          semantic_consent: d.has("semantic_consent"),
          feedback_consent: d.has("feedback_consent"),
        };
        busy(true);
        note("");
        try {
          onSave(await request<Account>("/me", "PUT", data));
        } catch (e) {
          note(message(e));
        } finally {
          busy(false);
        }
      }}
    >
      <p className="eyebrow">YOUR PROFILE</p>
      <h2>{p ? "About you" : "What should we call you?"}</h2>
      <p>
        Use a nickname. Your birthday stays private and can’t be edited after
        you save.
      </p>
      <div className="grid two">
        <label>
          Display name
          <input
            required
            name="name"
            minLength={2}
            maxLength={36}
            defaultValue={p?.name}
            placeholder="Your nickname"
          />
        </label>
        <label>
          Birthday · 18+ only
          <input
            required
            name="birthday"
            type="date"
            readOnly={!!p}
            defaultValue={p?.birthday}
          />
        </label>
        <label>
          Gender
          <select name="gender" defaultValue={p?.gender || "private"}>
            {["private", "woman", "man", "nonbinary"].map((k) => (
              <option key={k} value={k}>
                {k === "private"
                  ? "Prefer not to say"
                  : k === "nonbinary"
                    ? "Nonbinary"
                    : k === "woman"
                      ? "Female"
                      : "Male"}
              </option>
            ))}
          </select>
        </label>
        <label>
          Your country
          <select
            name="country"
            id="your-country"
            defaultValue={p?.country ?? ""}
          >
            <option value="">Prefer not to say</option>
            <CountryOptions countries={countries} />
          </select>
        </label>
      </div>
      <small>
        Adding your country lets people looking there find you. We don’t use
        GPS.
      </small>
      <details className="extra" open={!!p}>
        <summary>Interests, languages & filters</summary>
        <div className="editor">
          <label>
            Short bio
            <textarea
              name="bio"
              maxLength={500}
              defaultValue={p?.bio}
              placeholder="Something you’d like to share"
            />
          </label>
          <label>
            Interests · comma separated
            <input
              name="interests"
              defaultValue={p?.interests.join(", ")}
              placeholder="Music, cricket, travel"
            />
          </label>
          <label>
            Conversation topics
            <input
              name="topics"
              defaultValue={p?.topics.join(", ")}
              placeholder="Local bands, road trips"
            />
          </label>
          <h3 id="languages">Languages you speak</h3>
          <p>
            Choose up to eight in order of preference. Shared languages are
            always required.
          </p>
          <div className="tags">
            {languages.map((l) => (
              <button
                key={l}
                type="button"
                aria-pressed={langs.includes(l)}
                onClick={() =>
                  set(
                    langs.includes(l)
                      ? langs.filter((x) => x !== l)
                      : [...langs, l].slice(0, 8),
                  )
                }
              >
                {langs.includes(l) ? langs.indexOf(l) + 1 + " · " : ""}
                {language(l)}
              </button>
            ))}
          </div>
          <h2>Who you meet</h2>
          <div className="grid two">
            <label>
              Minimum age
              <input
                type="number"
                name="minimum"
                min={18}
                max={110}
                defaultValue={p?.minimum ?? 18}
                required
              />
            </label>
            <label>
              Maximum age
              <input
                type="number"
                name="maximum"
                min={18}
                max={110}
                defaultValue={p?.maximum ?? 110}
                required
              />
            </label>
            <label className="col-span-full">
              Required language
              <select name="required" defaultValue={p?.required ?? ""}>
                <option value="">Any shared language</option>
                {langs.map((l) => (
                  <option key={l} value={l}>
                    {language(l)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <fieldset>
            <legend>Allowed genders · leave empty for all</legend>
            <div className="tags">
              {["woman", "man", "nonbinary", "private"].map((g) => (
                <label key={g} className="choice">
                  <input
                    name="genders"
                    type="checkbox"
                    value={g}
                    defaultChecked={(p?.genders ?? initial?.genders)?.includes(
                      g,
                    )}
                  />
                  {g}
                </label>
              ))}
            </div>
          </fieldset>
          <label>
            Topics to look for
            <input
              name="preferred"
              defaultValue={p?.preferred.join(", ")}
              placeholder="Leave empty for any topic"
            />
          </label>
        </div>
      </details>
      {!p && (
        <small>
          We’ll look for a shared language. English is selected by default.
          Change it above.
        </small>
      )}
      <details className="extra" open={!!p}>
        <summary>Optional matching & privacy choices</summary>
        {(
          [
            [
              "allow_relax",
              "Broaden topic matching as I wait",
              "Start with all requested topics. Allow half after 30 seconds and any after 90. Other filters stay fixed.",
            ],
            [
              "semantic_consent",
              "Use AI to compare my profile",
              "Create and store a numeric embedding of my interests, bio and typed topics. Turning this off removes my vector.",
            ],
            [
              "feedback_consent",
              "Share feedback to improve matching",
              "If we both agree, use matching scores, language, waits, acceptances, connections, skips, ratings, blocks and reports for analytics and training. Withdrawing deletes my matching samples. Safety actions still apply.",
            ],
          ] as const
        ).map(([key, title, detail]) => (
          <label key={key} className="choice">
            <input
              type="checkbox"
              name={key}
              defaultChecked={p?.[key as keyof Profile] === true}
            />
            <span>
              {title}
              <small>{detail}</small>
            </span>
          </label>
        ))}
      </details>
      <p className="inline">
        <LockKeyhole size={16} />
        Voice is never recorded or analyzed by this app.
      </p>
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={saving || !langs.length}>
        <Check size={18} />
        {saving ? "Saving profile…" : "Save profile"}
      </button>
    </form>
  );
}
