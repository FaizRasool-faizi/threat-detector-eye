# Phase A pilot setup

Viewer can view cameras, incidents, evidence, analytics and telemetry. Operator can also operate configured cameras, acknowledge and resolve incidents, and record simulated dispatches and debriefs. Admin can also change camera registration, run discovery, edit zones and tripwires, and run manual deduplication. The current schema uses one shared site.

## Provision accounts

1. Store the account manifest in a restricted directory outside the repository. Set `PERIMETER_ACCOUNTS_FILE` to its full path for both Python processes.
2. Use `.venv\Scripts\python.exe -m src.auth` to enter each user's password and produce a unique salted hash. Store the output as `password_hash` for that user.
3. Format the manifest as a JSON object keyed by usernames. Each entry contains `role` with `admin`, `operator`, or `viewer`, and `password_hash` with the generated value. With no manifest configured the API has no login accounts.

## Local development

From the repository root, set `PERIMETER_API_PORT` consistently in the backend and Vite environments. The default is `8001`. `PERIMETER_API_ORIGIN` can specify a different Vite upstream. Run `start_backend.bat` and `start_frontend.bat`, then use the Vite URL to sign in. The browser uses one origin for `/api/v1`, `/outputs`, and WebSocket telemetry.

FastAPI serves media from `<repository>/outputs` by default. `PERIMETER_EVIDENCE_ROOT` can point to a different approved directory. Configure output generation to use locations within that directory if changing it. Use `/healthz` for an unauthenticated health probe. The account cookie is HttpOnly, SameSite Strict, and expires after eight hours. HTTPS uses a Secure cookie. Set `PERIMETER_SECURE_COOKIES=1` as an additional enforcement setting for HTTPS environments. Leave `PERIMETER_ALLOWED_ORIGINS` unset for same-origin deployments.

## Supervised pilot ingress

Build React with `npm --prefix frontend run build`. Keep the backend and Streamlit listeners on loopback. For Streamlit behind the pilot ingress, use this PowerShell command from the repository root.

~~~powershell
$env:PERIMETER_STREAMLIT_SHARED_SESSION = '1'
& .venv/Scripts/python.exe -m streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501 --server.baseUrlPath dashboard
~~~

Start Caddy with `caddy run --config deploy/Caddyfile.phase-a --adapter caddyfile` from the repository root. The configuration defaults to loopback. For an approved shared pilot, configure an HTTPS site address and the approved interface with `PERIMETER_SITE_ADDRESS` and `PERIMETER_SITE_BIND`. `PERIMETER_STREAMLIT_PORT` must match the Streamlit listener when overridden. Sign in at the site's root and open `/dashboard/` on that origin. The ingress runs an API session check on Streamlit requests, including media, downloads, and the WebSocket upgrade. The Streamlit server checks the session again before processing its widgets. Keep the raw Streamlit listener private because its native media routes rely on the ingress check. Validate the ingress on the deployment host before admitting pilot users. [Caddy forward authentication](https://caddyserver.com/docs/caddyfile/directives/forward_auth)

## Dispatch records

An explicit operator action records a simulated receipt in SQLite. The receipt identifies the operator and channel and carries the recorded time, status, and local receipt ID. Operators can file and retrieve a debrief after restart. An incident lifecycle status of `GUARD_DISPATCHED` represents the simulated transition in this phase.
