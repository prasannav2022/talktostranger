# Voice matching design

## Request flow

On Render, a single Uvicorn process serves the exported Next.js site and mounts FastAPI at /api. Render terminates HTTPS. The application uses private Render Postgres and Key Value, plus the existing email and password flow. The Render-specific build runs a quantized MiniLM ONNX graph with SentencePiece tokenization, token mean pooling and per-field normalization. The standard Docker stack retains Sentence Transformers. Voice connection grants always come from the backend.

The browser uses the same origin for Next.js and /api. In development Next.js forwards requests. The beta uses Caddy to route /api directly to FastAPI, set the client address and terminate HTTPS. In hosted mode Supabase handles Google sign-in with PKCE or email credentials. The API verifies the user with Supabase before linking a new identity to the requesting guest. FastAPI is the sole authoritative API in this phase. Additional NestJS, Prisma or Socket.IO layers from the wider brief are not needed for this slice. Polling every 1.9 seconds while looking and 3.7 seconds in a call renews presence. LiveKit transports audio directly. The matching service never subscribes to audio.

PostgreSQL holds accounts, login mappings, optional vector(384), safety records, durable offers and busy rows. The initial idempotent schema is apps/ai-service/schema.sql. Redis holds a sorted set keyed by identity and scored by last heartbeat, short-lived local sessions and rate limits. The In queue number counts age-eligible, unsuspended queued accounts with a live lease. It is refreshed every ten seconds. It is not the number of people who meet an individual user's preferences.

While searching, the counter excludes the requester. It counts the full eligible queue without exposing anyone’s private filters. POST /queue/filters takes the current search_id and explicit wide boolean. The transaction rejects stale changes, leaves the original queue clock and guest allowance intact and applies the requested mode to the current search only. The quick filters for age bands, gender and country can be paused independently by each participant. Numeric age limits, eligibility, language rules, blocks, suspensions, cooldowns and topic rules remain active. Polling and incoming matches use the same effective profile. Each fresh join starts with saved preferences.

A browser-specific guest cookie identifies a PostgreSQL guest row. A fresh eligible join decrements the allowance in the reservation transaction. Rejoining an existing live search, accepting, leaving or refreshing does not consume another entry. New searches after leaving or lease expiry count separately. Registration upgrades the same internal account with its safety history. The public /guest route cannot reset an existing cookie's quota. The matching_accounts view derives 18–110 eligibility from the saved date of birth using UTC. Existing accounts work without a separate flag. This is self-reported age.

## Matching invariant

1. Within a PostgreSQL advisory transaction lock, expire stale offers and calls, check the requester and load the online pool. Redis failure prevents new assignments.
2. Exclude self, suspended identities, empty profiles, out-of-range birthdays, busy accounts, either direction of a block or report, and unordered pairs matched within 24 hours. Both parties must meet one another's age bounds, selected age bands, gender and country filters. A named country requires the other person to have selected that country in their profile. Any country includes people who keep their country private. The quick picker sends a country selection and preserves the profile's language rules. One language must satisfy both required language settings.
3. Check each person's preferred topics against the other person's interests and typed topics. Without relaxation all requested topics are required. Opt-in changes the overlap threshold from 100% to 50% at 30 seconds and 0% at 90 seconds. No safety filter changes.
4. Rank the survivors. Equal scores favor earlier arrivals. Recheck the requester and ranked candidates in one Redis pipeline after scoring. Skip stale candidates and take the first remaining match. Active assignments require two busy rows keyed by user ID, in the same transaction as queue removal, guest counting and history. All eligibility-changing writes use this lock. Redis is a liveness hint. Stale Redis state cannot authorize an assignment without a durable queued account. If Redis removal succeeds but SQL rolls back, the affected user may need to rejoin.
5. Offers expire after 45 seconds. Only mutual acceptance can authorize a short-lived room-specific microphone grant. A 25-second idle lease and two-hour ceiling bound calls. A five-second sweeper releases stale rows and retries room deletion. Server-side LiveKit participant lists confirm successful connection. There is no recording, transcription, voice analysis or media storage.

## Scoring and evaluation

Factor | Weight | Normalization
---|---:|---
Common interests | 25% | Jaccard, neutral 0.5 for two empty sets
Language | 20% | Mean reciprocal preference position of the agreed language
Semantic | 20% | (1 + pgvector cosine similarity) / 2 or neutral 0.5
Preferences | 15% | Mean of both fractions of preferred topics matched, 1 if unrestricted
Reputation | 10% | Five prior three-star reviews, posterior mean mapped from 1–5 to 0–1
Waiting | 10% | Candidate wait in seconds divided by 180 and capped at one

Each component is bounded. The baseline uses normalized weights totaling 1. Consent enables separate local MiniLM encodings of interests, bio and typed topics. Their normalized mean is stored. A missing embedding never prevents a match. Disabling consent clears the vector.

Feedback requires both opt-ins. Each offer contributes two participant observations with directional features and wait, including the model arm selected by the initiating request. Outcome labels range from 0 for unsafe, skipped or unaccepted offers to 3 for positive connected calls. Training requires at least 1,000 ended sessions over a day old and 200 users. Historical offers are grouped by participant, with a chronological 80/20 holdout. Require outcome contrast, at least 100 training and 30 holdout groups, language support in both periods and no participant above 5% of either split. Compare mean NDCG@5 on the same groups. An administrator must review cohort quality, metric coverage and observational bias before enabling a model. There is no automatic promotion.

Allocation uses the initiating account UUID modulo 100. Unsupported languages and model errors fall back to the weighted baseline. A rollback sets traffic to zero and removes the selected model. Withdrawal removes affected observations, retires models that used that participant, and rolls back an affected active model. The dashboard groups the last 30 days of consenting participant offers by arm and language. Positive rate uses submitted responses. Repeat rate uses connected calls only. Other event rates use participant offers. Median and nearest-rank P95 exclude abandoned queues. Language acceptance gap needs two languages with 30+ offers each. These descriptive numbers are subject to selection bias and cross-arm interference. They do not establish causality.

## Limits

A global lock and exhaustive candidate scan favor simple assignment guarantees at development scale. Evaluate throughput, lock contention, heartbeat latency, retention, overlapping experiments, subgroup coverage and abandonment before scaling. A future multi-shard design must keep the unique user claim across all shards.
