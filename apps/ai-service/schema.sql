CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS accounts (
 id uuid PRIMARY KEY, profile jsonb,
 suspended boolean NOT NULL DEFAULT false, admin boolean NOT NULL DEFAULT false,
 embedding vector(384), queued double precision,
 CHECK (embedding IS NULL OR (profile->>'semantic_consent')::boolean IS TRUE)
);
-- Search-only consent is independent of the saved profile. Clear it on rejoin.
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS wide_search boolean NOT NULL DEFAULT false;
CREATE OR REPLACE VIEW matching_accounts AS
 SELECT id,profile,suspended,admin,embedding,queued,
   coalesce(extract(year FROM age((now() AT TIME ZONE 'UTC')::date,
     (profile->>'birthday')::date)) BETWEEN 18 AND 110,false) AS adult, wide_search
 FROM accounts;
CREATE TABLE IF NOT EXISTS local_login (
 email text PRIMARY KEY, password_hash text NOT NULL, id uuid UNIQUE REFERENCES accounts
);
CREATE TABLE IF NOT EXISTS guests (
 id uuid PRIMARY KEY REFERENCES accounts, cookie_hash text UNIQUE NOT NULL,
 searches int NOT NULL DEFAULT 0 CHECK(searches BETWEEN 0 AND 5),
 expires timestamptz NOT NULL DEFAULT (now()+interval '180 days')
);
CREATE TABLE IF NOT EXISTS identities (
 subject uuid PRIMARY KEY, person uuid UNIQUE NOT NULL REFERENCES accounts
);
CREATE TABLE IF NOT EXISTS sessions (
 id uuid PRIMARY KEY, a uuid NOT NULL REFERENCES accounts, b uuid NOT NULL REFERENCES accounts,
 lang text NOT NULL, created double precision NOT NULL, deadline double precision NOT NULL,
 accepted_a boolean NOT NULL DEFAULT false, accepted_b boolean NOT NULL DEFAULT false,
 live double precision, connected double precision, ended double precision,
 cleanup boolean NOT NULL DEFAULT false, CHECK (a<>b)
);
CREATE INDEX IF NOT EXISTS recent ON sessions(least(a,b),greatest(a,b),created DESC);
CREATE INDEX IF NOT EXISTS pending ON sessions(deadline) WHERE ended IS NULL;
CREATE TABLE IF NOT EXISTS busy (
 person uuid PRIMARY KEY REFERENCES accounts, session_id uuid NOT NULL REFERENCES sessions,
 seen double precision NOT NULL
);
CREATE TABLE IF NOT EXISTS safety (
 actor uuid NOT NULL REFERENCES accounts, target uuid NOT NULL REFERENCES accounts,
 kind text NOT NULL CHECK(kind IN ('block','report')), reason text,
 session_id uuid REFERENCES sessions, PRIMARY KEY(actor,target,kind), CHECK (actor<>target)
);
CREATE TABLE IF NOT EXISTS models (
 id uuid PRIMARY KEY, trained_at timestamptz DEFAULT now(), artifact text NOT NULL,
 results jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS policy (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton), config jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS contributors (
 model uuid REFERENCES models ON DELETE CASCADE, person uuid REFERENCES accounts,
 PRIMARY KEY(model,person)
);
CREATE TABLE IF NOT EXISTS changes (
 actor uuid REFERENCES accounts, changed_at timestamptz DEFAULT now(), config jsonb NOT NULL
);
-- A row is created only if both participants opted into measurement.
CREATE TABLE IF NOT EXISTS observations (
 session_id uuid REFERENCES sessions ON DELETE CASCADE, actor uuid REFERENCES accounts,
 peer uuid REFERENCES accounts, lang text NOT NULL, arm text NOT NULL, model text, weights jsonb NOT NULL,
 features jsonb NOT NULL, waited double precision NOT NULL, created double precision NOT NULL,
 accepted boolean NOT NULL DEFAULT false, connected boolean NOT NULL DEFAULT false,
 repeated boolean NOT NULL DEFAULT false, skipped boolean NOT NULL DEFAULT false,
 blocked boolean NOT NULL DEFAULT false, reported boolean NOT NULL DEFAULT false,
 rating smallint CHECK(rating BETWEEN 1 AND 5), positive boolean,
 PRIMARY KEY(session_id,actor)
);
CREATE INDEX IF NOT EXISTS feedback_peer ON observations(peer) WHERE rating IS NOT NULL;
CREATE INDEX IF NOT EXISTS feedback_created ON observations(created);
