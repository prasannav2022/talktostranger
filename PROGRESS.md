# Progress

VibeTalk now supports a guest-first voice search by country. Manual age approval is removed. The matching service uses the saved birthday on every eligibility check. The queue now explains when other searchers are incompatible. Both people can independently pause the three quick filters during their current search.

## Render preview

The [VibeTalk website](https://vibetalk-f4ob.onrender.com/) went live on December 24, 2026 from commit `0f411e3` on the `render-vibetalk` branch. The Render Blueprint created one free Docker web service, a free PostgreSQL 17 database and a free Key Value instance in Singapore. Both data stores block public access. Automatic deploys and Blueprint sync are off. The three previous Python services were left unchanged.

Verified the public HTTPS page, its CSS and JavaScript, and the readiness, configuration and availability endpoints. The app reported working database and Key Value connections. Unauthenticated account and admin requests returned 401. API docs and the OpenAPI schema returned 404. The browser showed the country selector, five guest searches and a disabled voice search while LiveKit Cloud was unconfigured. No test users or synthetic matches were added to the hosted database.

Render lists January 23, 2027 as the free database expiry. Use disposable test data and plan a migration before then if anything needs to be retained. See [deployment notes](DEPLOYMENT.md#render-preview).

## Verified locally

- Render preview prepared on the render-vibetalk branch. The Blueprint passed Render's JSON schema. The exported Next.js build, TypeScript, ESLint, Ruff, 53 Python tests and five Chrome tests passed with disposable services. The browser run used a loopback adapter for test storage and LiveKit with a test-only CSP adjustment. Two pairs connected and ended. A locally sampled compact encoder run peaked at 374 MiB on Windows. Ten multilingual and boundary token sequences matched the original tokenizer. This is not a Render capacity measurement or an evaluation of matching quality.

- 41 Python tests passed with all integrations enabled, including concurrent pair claims, disjoint age filters, hard safety gates, live availability, guest quota races, guest upgrade, consent withdrawal, model activation and rollback. Added release credential validation, public proxy header and cookie checks, legacy-profile eligibility, reciprocal country selection and fallback when the highest-ranked match goes offline.
- Actual CPU MiniLM returned 384-dimensional vectors. Verified PostgreSQL 18 with pgvector storage, cosine self-distance and removal. Redis 5.0.14.1 native Windows test instance served the sorted set and limiter. Deployment targets Redis 7.
- Two Python LiveKit RTC clients connected to local LiveKit 1.14.1. One published a generated tone and the other received nonzero audio. Verified server confirmation, ending, rating, duplicate rejection and reporting. No private microphone capture.
- Deterministic five-language simulation with seed 721 and 600 arrivals produced 30 exclusions, 254 pairs, 36 abandonments and 26 remaining. Median wait among paired participants was 14.84 simulated seconds and P95 was 103.45. Synthetic arrivals and outcomes only. No inference about production quality or uplift.
- Next.js production build, standalone TypeScript, ESLint and Ruff passed. Five Chrome tests passed against an isolated local stack, covering guest onboarding, phone and desktop layout, country persistence, the rules dialog and a two-guest LiveKit connection with generated media. Also verified the hosted Google authorization request against a simulated provider. No real Google login was attempted. Reproduced the incompatible age-band scenario using two disposable visitors. Widening only one side kept the pair waiting. Widening both sides allowed a mutually accepted LiveKit call. The test checked refresh, the guest quota and restoration of saved settings. The proxy test exposed a missing client address on development requests. It now uses a shared fallback limiter when no address is available.
- Warnings during integration tests were the local LiveKit development key length and Starlette's test-client HTTP transport deprecation.
- Both Compose files passed config validation. Caddy validated the HTTPS configuration. The provisioning command ran twice against an isolated database and the runtime role could read the eligibility view.

## Next verification

Supabase project `VibeTalk` (`bsriawdyoszemigdpiqz`) is active in ap-southeast-1. The initial VibeTalk PostgreSQL schema and pgvector migration were applied on December 24, 2026; no tables contain user or test data. Configure the server `DATABASE_URL`, `SUPABASE_URL` and publishable key before testing hosted login. The Supabase audit reports RLS disabled on the public application tables; do not expose those tables through Supabase Data API until reviewed policies are applied.

- Executed December 24, 2026: Python tests passed with 38 tests and 15 integration skips; Ruff passed. Supabase was active and healthy, the migration was present, and account/guest/identity counts were zero.
- Repository fix: `render.yaml` now declares `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and `LIVEKIT_API_SECRET` as dashboard-managed environment variables for the `vibetalk` Render service. Updating `.env.example` cannot change the hosted Render service. Use the Render dashboard for live credentials, never commit them to source. `/api/config` must report `"voice":true` before live-device voice verification. OAuth redirect settings remain separate.
- Render deploy resolution: deploy `dep-dcmjlkqvcj2c739ncgu0` belonged to the separate native Python service `talktostranger-3`, not `vibetalk-f4ob`. Its branch was `main` and build command was `poetry install`; the root `pyproject.toml` is not a Poetry package, so the build failed with missing `[project.name]` and `[project.version]`. The accidental service was left unchanged. LiveKit credentials were copied into the existing Docker-based `vibetalk-f4ob` service and redeploy `dep-dcmk1r4s728c7396769g` reached `live`. `/api/config` now reports `"voice":true` and `/api/ready` reports `ready:true`.

Connect the LiveKit Cloud project to the Render web service and redeploy. Verify the voice configuration, guest account upgrade, two-person call and TURN on separate devices and networks. Email/password login is configured. Hosted sign-in has not been tested. Supabase and Google login remain optional.

The Oracle Resource Manager stack for a dedicated Ubuntu Arm host is in deploy/oracle. Terraform 1.5.7 with the signed oracle/oci 7.32.0 provider passed local validation. Oracle sign-in, quota checks, the tenancy plan and deployment are pending. The stack accepts a public SSH key and single administrator address. Application credentials stay on the server.

Confirm moderation, age assurance, recovery, data deletion and support arrangements before public promotion. See DEPLOYMENT.md. The weighted ranker remains active. There is no representative production cohort or measured improvement claim.
