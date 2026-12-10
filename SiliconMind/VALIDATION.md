# Validation report

Input: fdra.zip, uploaded 2026-12-09; source had a missing diagnostic engine instance and hardcoded telemetry database path. Original input was not modified. Implemented the four recovery phases in the extracted working copy; release remains conditional on Windows/frontend checks.

## Executed and passed

- `python -m pytest backend/tests -q`: 13 tests passed (3 existing, 10 new).
- Database concurrency: 800 operations, 16 threads (200 writes, 600 reads), zero exceptions and 200 expected persisted rows.
- Original database migration: 613 original raw rows preserved, all GPU values valid JSON after migration; SQLite `integrity_check` returned `ok`.
- Weighted rollup: incremental 30% + 90% CPU samples yielded 60%, count 2; idempotent reruns and weighted daily rollover passed.
- Storage budget: temporary 11 MiB synthetic record under 10 MiB budget triggered full state, compacted after aggregation, retained the sample count, resumed writes.
- Collector restart after simulated initial failure; multiple writes and clean stop.
- Empty ML baseline, invalid/missing sensors, synthetic extreme outlier and feature selection.
- Synthetic namespaced Windows Event XML parse and temporal correlation.
- Settings validation/persistence; diagnostic history deduplication; FastAPI endpoint tests.
- Actual Linux host smoke test: /health and /api/v1/system/status 200, CPU/RAM/storage present, at least two collector writes, diagnostics endpoint 200 with model not ready, history endpoint 200, clean shutdown.
- TypeScript syntax-only transpilation with globally installed TypeScript: no syntax errors. This is NOT full TypeScript type checking.

## Not verified

- `npm install` attempted; failed with EAI_AGAIN for registry.npmjs.org. Full `npm run build`, actual dependency typecheck, browser interaction and end-to-end React integration have not been executed.
- Native Windows hardware access, NVIDIA GPU readings, real Windows Event Log permissions and API calls, Windows installer and extended long-running load test are not verified.
- Python tests ran under Linux Python 3.13 with installed FastAPI 0.128.2, scikit-learn 1.8.0 and httpx 0.28.1, not the target Windows Python 3.12 pinned dependency set. Test that set before release.
- ML statistical accuracy is not validated on long-term real-world data. No calibrated probability is reported. No claim of guaranteed lock-free behavior under every workload.
- Git metadata, local IDE/agent configuration and build/cache artifacts omitted; no Git commit/push was performed. Source archive has no bundled dependency installations.
