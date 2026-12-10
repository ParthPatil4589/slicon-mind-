# SiliconMind

Offline, local Windows hardware telemetry and diagnostics. FastAPI, SQLite, React/TypeScript, psutil, optional NVIDIA NVML and Windows Event Log access, and an in-memory scikit-learn Isolation Forest. No LLM, API keys, external services, or internet access at runtime. The initial dependency installation needs internet (or a populated local package cache).

## Windows quick start (PowerShell)

Install **64-bit Python 3.12** and **Node.js 22 LTS** (with npm). Open PowerShell in the extracted `SiliconMind` folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm install
npm run build
cd ..
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000> in a browser. The backend serves `frontend/dist` when it exists; a separate frontend server is not required in production. Press Ctrl+C to stop. `setup.cmd` and `run.cmd` provide the same workflow from Command Prompt or Explorer. Run only one server process; do not use multiple Uvicorn workers or expose the app to the network. On subsequent launches, run `run.cmd` or the last PowerShell command. If port 8000 is already occupied, stop the other local instance or choose another production port.

### Developer mode

Terminal 1 (from project root):

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Terminal 2 (from project root):

```powershell
cd frontend
npm run dev
```

Open <http://127.0.0.1:5173>. Vite proxies API calls to port 8000. For tests, from the project root run `.\.venv\Scripts\python.exe -m pytest backend/tests -q`. From `frontend` run `npm run typecheck` and `npm run build`.

## Usage

- Dashboard: live CPU, RAM, disk, GPU, temperatures, VRAM, uptime and process counts.
- Health Monitor: selectable history windows, including read/write throughput.
- Diagnostics: manually run analysis or view the latest manually requested result. The backend also samples diagnostics every 60 seconds. Model readiness requires at least 20 valid historical samples excluding the current sample; at the default interval this takes roughly two minutes on a fresh store. Statistical outliers and threshold warnings are not diagnoses of hardware failure.
- Anomaly History: persisted diagnostic results, timestamps, scores and flags. Normal results are also recorded when the model is ready.
- Event Logs: recent Windows System warning/error events, refreshed about once per minute. Permission or sensor failures are shown rather than disguised as zero.
- Settings: collection interval, storage budget and retention; stored in SQLite.
- Export Diagnostics: saves the last manually run result as a local JSON file; excludes raw Windows event messages from the event lists and correlation records. The export still includes hardware metrics and diagnostic observations; review before sharing.

## Database

The active database defaults to `silicon_mind.db` in the project root, independent of the current working directory. A fresh database is created automatically. Set `SILICONMIND_DB_PATH` before starting the backend to use another file. The release does not activate the old data automatically because the supplied history includes RTX 3080 entries and may represent a different or simulated machine. An optional migrated copy is included at `legacy-data/migrated-history.db`; all 613 raw rows were preserved and GPU fields converted to JSON. Legacy timestamps were interpreted as India local time (UTC+05:30). Original ZIP is not modified.

To use that history, stop the server and run `Copy-Item legacy-data\migrated-history.db silicon_mind.db` **only if the destination does not exist or after backing it up**. Alternatively, use `$env:SILICONMIND_DB_PATH = (Resolve-Path 'legacy-data\migrated-history.db').Path` before launching (this modifies the selected archived database; copy it first if you want to keep it unchanged). Historical data will influence ML baseline training if imported.

For a different pre-v2 database, a `.pre-v2.bak` backup is created before migration; naive timestamps use the machine's local timezone unless `SILICONMIND_LEGACY_OFFSET_MINUTES` is set. WAL mode, busy timeout, serialized writes and transactions protect the database. Default retention: raw 7 days, hourly 90 days, daily 365 days, diagnostics 180 days. Raw data is rolled into weighted summaries before deletion; pressure can shorten raw retention, and a budget or low disk limit may temporarily pause new persisted samples while live monitoring continues. A large existing database may require free temporary space for SQLite VACUUM. The 100 MB budget is a soft target, not a hard byte limit. Do not delete WAL files manually while running.

## API

API documentation: <http://127.0.0.1:8000/docs>. `/health` confirms server availability; `/api/v1/system/status` can briefly return 503 until telemetry is ready. Other endpoints: `/api/v1/history?hours=24`, `/api/v1/diagnostics` (POST recommended), `/api/v1/diagnostics/history?hours=24`, `/api/v1/analytics`, `/api/v1/settings` (GET/PUT). All values are local; timestamps use UTC. `null` means a sensor is not available. The model is held in memory and retrained; no serialized untrusted model is loaded.

## Validation and limitations

See `VALIDATION.md` for executed checks. This is a source release candidate, not a signed Windows installer. Windows NVML and native Windows Event Logs need testing on the target PC. Windows CPU temperature may be unavailable via psutil. The React build/typecheck requires npm dependencies and could not be fully run in the review environment; dependency download failed due to DNS/network restrictions. Run the build and manually test the UI on Windows before treating this as a final release. No Git remote was contacted or changed.
