# Deploy VibeTalk

## Render preview

Use the [Render Blueprint](https://render.com/deploy?repo=https://github.com/prasannav2022/talktostranger/tree/render-vibetalk) from the `render-vibetalk` branch. Check the workspace for an existing deployment first. This branch uses the repository root, `render.yaml` and `deploy/Render.Dockerfile`. The Docker build exports the Next.js UI and bundles it with FastAPI. One URL serves the interface and the same-origin API. No laptop or public tunnel is needed.

1. Check that the proposed web service, Key Value and PostgreSQL database all use the Free plan in Singapore. Both data stores must have empty external IP allow lists. Avoid duplicating existing services or accepting a paid substitute. The Blueprint generates the runtime password and resolves private store addresses. Set automatic Blueprint sync off to review changes before applying them.
2. The first start enables pgvector, installs the schema and grants the application role access. The application uses secure guest cookies and its built-in email/password login. Email ownership verification, recovery and Google login are unavailable in this configuration. Use disposable accounts. To enable Supabase instead, configure the same provider settings documented below before registering real members. Existing email identities do not migrate automatically.
3. Set `LIVEKIT_URL` (the project's wss:// address), `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` together in the **web service named `vibetalk`** Environment section and redeploy it. These variables are declared in `render.yaml` with dashboard-managed values. Keep keys server-side. Do not add them to Supabase or the browser configuration. While all three are absent, the UI reports calls offline and the API rejects new queue joins without spending guest searches. Partial settings stop startup. Verify `/api/config` reports `"voice":true` after the redeploy.
4. Check the service's HTTPS address, `/api/ready` (Postgres and Key Value) and `/api/config` (voice configuration). Verify the front page, guest count, two independent profiles, both acceptances, microphone, end call and block in two browsers. Confirm both participants joined on the LiveKit dashboard. The readiness check alone does not verify media.
5. [Free Render limits](https://render.com/docs/free) include idle spin-down after 15 minutes, a shared workspace hour allowance and database expiry after 30 days. Free Key Value can lose sessions and presence on restart. Restrict testing to disposable data, plan migration before expiry, and use the production checklist before a public launch. Render may require account verification. This configuration makes no paid upgrades.

The Render image bundles a checksum-verified quantized ONNX export of the same multilingual MiniLM model. It performs local CPU inference on consenting profiles. Model training remains an offline operation with the full Python dependencies. Test capacity on the actual host before increasing usage.

## Single VM alternative

This is a web app. Testers open a link in a browser. The VM runs Next.js, FastAPI, MiniLM, PostgreSQL with pgvector and Redis. LiveKit Cloud handles voice. Supabase handles account login only. You can move the same Compose project to a paid Linux server later.

## Choose the free services

1. Use the [Oracle Cloud Always Free listing](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm). Choose the home region carefully. Try one Ubuntu Arm64 VM.Standard.A1.Flex with 2 OCPUs, 12 GB RAM and a 50 GB boot volume, only if the console marks it Always Free and shows zero cost. Check the remaining allowance for your whole account. Avoid paid upgrades, additional storage and load balancers. Oracle can reclaim idle machines and free capacity varies. [Card verification](https://www.oracle.com/cloud/free/faq/) may place a temporary hold.
2. Point a public DNS name at the VM. A free [Duck DNS subdomain](https://www.duckdns.org/about.jsp) can work for a trial. Keep its update token private. For a permanent launch use a domain you control. Allow TCP 80 and 443 on the cloud and host firewalls. Limit SSH to your admin IP. Keep every other application port private. Caddy requests [automatic HTTPS](https://caddyserver.com/docs/automatic-https/) once DNS resolves correctly.
3. Create a [LiveKit Cloud Build](https://docs.livekit.io/deploy/admin/quotas-and-limits/) project. Copy the WSS URL, API key and secret to server settings only. At the time of review the free allowance included 5,000 WebRTC participant-minutes per month, 50 GB downstream and 100 simultaneous participants. Two people consume about two participant-minutes per call minute. Check remaining quota before each test. Free usage stops at the cap.
4. Create a [Supabase Free](https://supabase.com/pricing) project. Use the project URL and [publishable browser key](https://supabase.com/docs/guides/getting-started/api-keys). Set the site URL and allowed redirect to your exact HTTPS home page including the final slash. Follow [Google provider setup](https://supabase.com/docs/guides/auth/social-sign-in/auth-google) to add the Supabase callback URL to the Google web client, configure allowed test users and enable the provider. The Google client secret belongs in Supabase. Use an allowed domain and a consent screen appropriate for your audience. Try the redirect in the same browser as the guest profile.
5. The beta defaults to Google sign-in. Turn off unused providers in Supabase itself. The app's login toggles control what the browser shows. To offer email sign-up, configure [custom SMTP](https://supabase.com/docs/guides/auth/auth-smtp), test confirmation delivery and set EMAIL_LOGIN=true. Supabase's built-in sender restricts recipients to the project team. Always keep at least one configured provider.

Free limits and availability can change. Check the dashboards before creating resources. The machine size is a starting configuration. No capacity benchmark has been performed.

## Oracle Resource Manager option

The separate VibeTalk-Oracle.zip contains the three files in deploy/oracle at its root. It sets up infrastructure only. An existing suitable VM can skip this step. Never create a second VM without checking the remaining free allowance.

1. In the Oracle home region, [create a stack from the ZIP](https://docs.oracle.com/en-us/iaas/Content/ResourceManager/Tasks/create-stack-local.htm). Use Terraform 1.5 or later and a compartment you control. Leave automatic apply disabled. Verify the prefilled region, tenancy and compartment.
2. Supply just the OpenSSH public key, a trusted administrator IPv4 address with /32, and the availability domain number starting at 1. Keep the private key and all application credentials off the stack.
3. Run Plan. Expect one new VCN, gateway, route table, security list, subnet and Ubuntu 24.04 Arm VM. Confirm available free capacity, shape, storage, public IP and cost in the console before applying. The stack does not query billing. If capacity is unavailable, check another availability domain in the same region. Do not substitute a paid shape.
4. The network permits web traffic on TCP 80 and 443, SSH from the supplied address only, and path MTU discovery. It does not modify existing networks. Cloud-init installs Docker from its official Ubuntu repository. Check the host key against the instance console, connect as ubuntu, then check sudo cloud-init status --wait and test -f /var/lib/cloud/vibetalk-ready.
5. Transfer VibeTalk-source.zip to the VM over SSH, extract it in the private vibetalk directory and enter the extracted VibeTalk folder. Use sudo for Docker on the provisioned host. Continue with the server settings below. The application only becomes reachable after configuration, startup, DNS and HTTPS checks.

The stack prevents accidental destruction of the VM while its lifecycle guard is in place. Back up the database before changing the stack or deleting any resources. A successful local Terraform validation does not demonstrate that a tenancy can allocate a VM.

## Start the beta

Install [Docker Engine with Compose](https://docs.docker.com/engine/install/ubuntu/) on the VM. Transfer the source ZIP over SSH and extract it. Keep this machine separate from development. In the extracted VibeTalk directory on the server, run

```sh
umask 077
cp -n .env.release.example .env.release
chmod 600 .env.release
openssl rand -hex 32
```

Run the last command three times to generate distinct passwords. Edit .env.release on the VM. Enter the hostname without a scheme in SITE_HOST, three different passwords and the provider settings described above. Use the bare HTTPS and WSS origins without paths. Never upload the completed file, paste secrets into chat or commit it.

```sh
docker compose --env-file .env.release -f compose.release.yml config --quiet
docker compose --env-file .env.release -f compose.release.yml up --build -d
docker compose --env-file .env.release -f compose.release.yml ps -a
```

The one-time provision service should exit with status 0. The app runs under a separate database login. Only Caddy publishes ports, and the app trusts this proxy to replace its client-IP header. A second upstream proxy needs a separate trust configuration. Redis is ephemeral on a private single-host network. The SQL data and certificates live in named volumes. Keep the same project name and credentials for restarts.

Open the HTTPS site and check /api/ready returns a true ready value. This checks the database and Redis. Verify login and media separately. The first opt-in to semantic matching downloads the local model. Try this with a test profile before inviting others. Use the beta file for all server commands. The default docker-compose.yml binds to loopback and uses test credentials.

## Check before inviting the public

- Use two consenting adults on separate devices, one on mobile data and one on Wi-Fi. Try Any country, then a specific country. Both accounts need compatible filters, a shared spoken language and an active search. A previous match is excluded for 24 hours, so use new test identities for the second call.
- Test microphone denial, mutual acceptance, audio in both directions, TURN on restricted networks, interruptions, hang-up, report, block and a sixth guest search. Verify Google login returns to the same site. Test member sign-out and sign-in.
- Start with a small invited group. Set up a monitored abuse contact, a report review and suspension process, account deletion, data retention, backups and recovery. Review the age rules for your audience. Birthdays are self-reported. See [SECURITY.md](SECURITY.md). The in-app rules are a summary of app behavior.
- Compare two real calls against the provider usage dashboards before estimating capacity. Monitor storage, CPU, restarts, acceptance, waiting times and moderation workload. Do not assume a particular number of users per server.
- Take an encrypted off-host backup before an update. A sample database export on the Linux VM is shown below. The file contains personal data. Keep it outside the source directory and protect it immediately.

```sh
umask 077
docker compose --env-file .env.release -f compose.release.yml exec -T db pg_dump -U vt_owner -d vibe -Fc > "$HOME/vibe-$(date +%Y%m%d-%H%M%S).dump"
```

Rehearse recovery into an empty, isolated database with the same roles. For a move, pause new traffic, take a final export, restore it, update DNS and OAuth redirects as necessary, then test before switching users. Keep the previous version and backups until verification. Never use down -v on a server with real data.

## Verification boundary

The release Compose and Caddy configurations were validated locally. The database provisioning command ran twice against a disposable native PostgreSQL instance. Linux container startup, public certificates, provider credentials, real OAuth callbacks, mobile networks and TURN need live verification. No paid services are required for the suggested small trial if all provider limits and eligibility requirements are met.
