# Verification

Use a private disposable database, Redis database and LiveKit test server. Never point integration tests at production. From the project root, with the service dependencies installed and Python 3.12 active:

```powershell
python -m pytest -q
ruff check apps/ai-service tests
```

For the complete suite, export DATABASE_URL, REDIS_URL, LIVEKIT_URL, LIVEKIT_API_KEY and LIVEKIT_API_SECRET for test services first. Use the local server's client-reachable URL. Set MODEL_PATH to the downloaded MiniLM directory or the model ID, then run:

```powershell
python -m pip install livekit==1.4.0
$env:AUTH_MODE = "local"
$env:VT_INTEGRATION = "1"
$env:VT_AUDIO = "1"
$env:MODEL_PATH = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
python -m pytest -q
```

The tests provision temporary schemas with randomized names, isolate queue keys and drop only their own temporary schemas. Without the flags, integration checks skip. The audio test publishes a generated tone and checks decoded samples on a separate client. No microphone, recording or playback is needed. For the simulation alone, run python -m pytest tests/test_simulation.py -q.

In apps/web, after npm ci:

```text
npm run lint
npm run build
npm run check
npx playwright install chromium
npm test
```

Start the app before the browser tests. VT_WEB defaults to http://localhost:3000. For the two-context browser audio scenario use a fresh local test stack with AUTH_MODE=local, VT_BROWSER_CALL=1 and an empty queue. Set VT_CHANNEL=chrome for installed Chrome. Do not set that flag against any environment with real users. The test browser uses generated media. Real Android, iOS, Safari, output routing, background call behavior, microphone permissions and TURN still need physical testing.

To reproduce a filter conflict, use two new guests who are 18–24. Select only the 25–32 partner band on both. Verify one other person appears in each queue with no offer. Choose Widen this search on one side, reload it and verify no offer. Widen on the other side and verify both can accept. Check the quota remains at four and saved filters return after the call.

Try five queue joins, leaving between each. Refresh during a join. Verify the sixth prompts signup. Test both directions of block, a suspended account, disjoint age bands and conflicting required languages. Verify an eligible birthday can search immediately. Check that the country picker and quota survive a refresh. No country-code field should appear. Test that an undisclosed country cannot satisfy a specific country filter. Turn off model consent and inspect the stored vector and trial policy.

The Google browser test substitutes an isolated provider and checks the authorization URL and PKCE challenge only. It sends no real credentials. For release validation, use docker compose --env-file .env.release -f compose.release.yml config --quiet and run caddy validate --config deploy/Caddyfile --adapter caddyfile with SITE_HOST, SUPABASE_URL and LIVEKIT_URL set. Test complete login, audio and access controls on the actual server before sharing widely.
