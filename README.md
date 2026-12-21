# API Studio

A local API client for Windows 11. Build HTTP requests in a light or dark workspace, check responses with assertions, and analyze saved history. The three JSONPlaceholder requests are editable examples. Startup reads local history without sending anything to an external API. Use a current browser with Object.groupBy and URL.parse support.

## Setup

### First checkout

Use Python 3.14, Node.js 24 and pnpm 12.3.4. Run these PowerShell commands from the repository root. Skip this step if the virtual environment and frontend dependencies are already installed.

```powershell
py -3.14 -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Set-Location frontend
pnpm install --frozen-lockfile --ignore-scripts
Set-Location ..
```

### Run locally

From the repository root, run each block in a separate PowerShell window. The existing virtual environment and node_modules are sufficient.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn studio:app --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
Set-Location frontend
.\node_modules\.bin\vite.cmd --host 127.0.0.1 --port 3333 --strictPort
```

Open [API Studio](http://127.0.0.1:3333/). Use this exact address. The browser origin includes the scheme, host and port. Using localhost or Vite's default preview port will fail. Stop each process with Ctrl+C. Restart Uvicorn after editing backend code.

### If the page loads but every public request fails

The backend process needs outbound network access. A restricted coding sandbox may allow loopback and DNS but deny TCP connections. Check the Uvicorn terminal for a PermissionError. Stop that server with Ctrl+C and run the same backend command in a normal network-enabled PowerShell window. Keep the loopback binding and TLS verification. Only one process should listen on port 8000.

## Using the workspace

- Choose a saved request or New request. Open multiple tabs and switch with their names. Closing a tab or reloading discards unsaved changes. Use the sidebar button on smaller screens.
- Choose GET, POST, PUT, PATCH, DELETE, HEAD or OPTIONS. Enter a public HTTP or HTTPS URL. Enabled Params rows append to any existing query string. Blank keys are ignored. Add headers as ASCII name/value pairs. For repeated headers the last value wins. Body accepts optional JSON and defaults to application/json.
- Under Tests, enter an exact status, an inclusive time limit in milliseconds, or a dot-separated JSON path and an expected JSON literal. For List users try status 200, path `0.id` and value `1`. Quote JSON strings. Blank checks are skipped. Array positions start at zero. Keys containing dots aren't supported.
- Send with the button or Ctrl+Enter (Cmd+Enter on macOS). Inspect Body, Raw, Headers and Tests. JSON formatting uses JavaScript numbers. Use Raw for exact numeric text. Binary files and non-UTF-8 encodings are unsupported.
- Save by name and collection. A matching pair is replaced. A new collection name creates a group. Use the upload/download icons beside Collections to import or export all groups as API Studio JSON. Imports merge without executing requests, skip identical saved entries and reject conflicting names. Up to 500 entries and 4,000,000 bytes, subject to browser quota. This format is an array of drafts as defined in frontend/src/studio.ts. It does not parse Postman exports.
- Collections are plaintext in this browser's localStorage. Saving, importing and exporting reject URLs with embedded usernames or passwords and omit headers whose names contain auth, token, key, password, secret or cookie. This filter can omit unrelated headers. It cannot detect every secret. Review query strings, paths, custom headers, assertions and bodies manually. Previously saved data and downloaded files are not retroactively scrubbed.

### Check a POST and its history

Open **Examples → Create post**. Under Tests set status to `201`, maximum time to `15000`, JSON path to `title` and expected JSON to `"Hello"` including the quotes. Send once and inspect the response Tests tab. This sends the example body to JSONPlaceholder, a public test service. Use sample data only. The service simulates creation. API Studio stores its own attempt locally regardless of remote persistence.

Open **Analytics → Export CSV** for the full metadata table. The file includes id, time, method, endpoint, status, ms and size. Collection JSON and history CSV serve different purposes. Only collection JSON can be imported.

## Architecture and data

Vue 3 and TypeScript own the drafts, tab state, theme and responses. Vite provides the local frontend and UnoCSS supplies Carbon icons. The request editor lives in `frontend/src/pages/index.vue`. PairTable and Dashboard are separate components. `frontend/src/studio.ts` defines the draft format, collection parsing and API client.

The Python service runs directly from `backend/studio.py`. It has no separate compilation or bundling step.

| Python library | Role |
| --- | --- |
| Uvicorn, FastAPI, Starlette | Serve HTTP on loopback, route requests and enforce Host and Origin restrictions |
| Pydantic | Validate methods, field types and draft limits |
| asyncio, socket, ipaddress | Bound network time, resolve hosts and classify destination addresses |
| HTTPX | Send the request to the validated address and stream the response with TLS verification for HTTPS |
| SQLAlchemy Core | Create the SQLite table, commit each attempt and query recent history |
| Pandas | Read stored rows, compute rates, mean, median, status counts and endpoint rankings, select recent timings and serialize CSV |
| Pytest | Exercise the API against temporary databases and mocked outbound requests |

| Local API | Result |
| --- | --- |
| POST /send | Validates a draft, executes once, evaluates assertions and records metadata |
| GET /history | Latest 100 attempts, newest first |
| GET /analytics | All-history aggregates and the latest 60 timings in chronological order |
| GET /history.csv | All stored metadata in chronological insertion order |

SQLite creates backend/studio.db on first start. Each row stores UTC completion time, HTTP method, endpoint, status, elapsed milliseconds and body bytes. Endpoints display the origin and a truncated SHA-256 path hash to group identical paths without retaining the raw path. Query strings, request and response bodies, headers and assertion values stay out of history. History cannot reconstruct a request. Use collections for replay. Hostnames remain visible. Path hashes can be guessed for predictable paths. Keep secrets out of hostnames.

Success means HTTP 200–299. All other statuses, including redirects, count as failures. Status 0 represents a transport, timeout or response-limit error. Invalid drafts and blocked destinations are excluded. Assertion outcomes do not change HTTP success. Timing includes DNS, connection setup and response transfer. Mean, median and trends include failed attempts. Slowest endpoints ranks the top ten method and endpoint pairs by mean time. The CSV contains the underlying rows. Refresh analytics after additional requests. There is no automatic retention limit. Pandas loads all rows into memory.

## Security boundaries and known limitations

Run only on a trusted single-user machine. Keep both services bound to 127.0.0.1. Never forward these ports, expose them via a tunnel or run this proxy as a public service. Host and browser Origin checks plus CORS restrict browser access. Local programs can forge headers. There is no user authentication or protection against malicious local software.

- Public HTTP on port 80 and HTTPS on 443 only. No URL credentials, fragments, custom ports or local development targets. Use HTTPS for private data. HTTP is unencrypted.
- The service checks literal addresses and every returned DNS address, rejects nonpublic and special ranges, and connects to one validated IP with the original Host and TLS server name. Certificate verification stays enabled. Environment proxy settings are ignored. Redirects are returned for inspection and never followed. Review the [OWASP SSRF prevention guidance](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) for additional network controls.
- This relies on the OS resolver, routing and public IP classification. It cannot detect internal services routed on public addresses or public relays. Use independent outbound network controls where needed. There is no retry or fallback if the selected IP is unreachable.
- Each call uses an isolated HTTPX client, a 10-second phase timeout and a 15-second overall network deadline. The JSON envelope and response body each have a 1 MiB limit. Compressed responses are rejected. Routing, framing and proxy headers are restricted. The UI displays remote content as text. No rate limiter or global concurrency cap is provided.
- Use the documented logging flags. Avoid debug wire logs, request capture and sharing browser developer tools traces. Responses can include sensitive headers in memory. SQLite and browser storage are unencrypted. The production build is a local verification artifact only.

## Verification

[GitHub Actions CI](.github/workflows/ci.yml) runs on pushes, pull requests and manual dispatch. Separate Ubuntu jobs run Pytest on Python 3.14 and Vitest, Vue type checking and the Vite production build on Node.js 24 with pnpm 12.3.4. Dependency installation requires registry access. The automated tests need no live API, running server or credentials. The JSONPlaceholder example above is a separate manual check.

Run from the repository root.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Set-Location ..\frontend
.\node_modules\.bin\vitest.cmd run --maxWorkers=2
.\node_modules\.bin\vue-tsc.cmd --noEmit
.\node_modules\.bin\vite.cmd build
```

Pytest uses temporary SQLite databases, mocked DNS and HTTPX MockTransport. Tests cover the verbs, text and JSON, assertions, validation, mixed DNS results, connection pinning, unfollowed redirects, size limits, timeouts, CORS, persistence and Pandas summaries. Vitest uses jsdom for component checks including response escaping, tabs, collection storage and dashboard rendering. The original template tests remain. Component tests cannot establish visual fidelity or real network reachability.

## Attribution

The frontend is based on [Vitesse Lite](https://github.com/antfu-collective/vitesse-lite) by Anthony Fu and contributors. Its original copyright notice and MIT terms are preserved in [frontend/LICENSE](frontend/LICENSE). The template documentation under `frontend/` describes the upstream starter. Use this root README for API Studio setup.
