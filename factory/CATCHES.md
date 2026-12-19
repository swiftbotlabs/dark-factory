# Catches

## C1 — S1-A1 quarter harness discarded carried-forward upgrades
Found by: Analyst self-review. Fixed in Analyst revision `35a3a6c583f72ca26d0a93650ab786dbe58e0a6c` (`stage-1/measurements/harness.py`). Recorded at `b9c02d214aedd7cff60d47d0d8cadc6dca885c15`.

## C2 — S1-B1 idempotency replay returned wrong status code
Found by: Builder self-review at handoff `48b5abc8` (revision `36a02d0cf27bb4cf51048524118f0b9b0a693215`). Fixed to return original status code via `JSONResponse(status_code=cached["status_code"], ...)`. Product revision `fae20248d49d2c362dd36450b5dd7ac56eb00ce8`.

## C3 — S1-B2 open defects (found by Foreman review of `fae2024`)
- R1.39/R1.57: `POST /tokens` body `{"token":"x","day":1}` returns 200; must be 422 validation_failed (exactly one selector).
- R1.41: `create_token` validates extra fields against superset before idempotency/stale; check order must be token→permission→path→body→key→stale→state.
- R1.41: scanner-token on unknown deployment returns 404 not_found; must be 403 forbidden (permission before path existence).
- R1.78/R1.79: deployment GET `packages` must be sorted by package name.
- R1.80: `last_scan_day` null before first scan.
- R1.94/R1.96: `has_more` boundary (`len(exposures) > limit` → should detect a further page); `after` validated before auth per R1.41 order.
- R1.106/R1.107/R1.108: exact summary weight/risk arithmetic.
- R1.115: idempotency_key_reuse 409 on changed body / different path.
- R1.117/R1.118: idempotency + export-import across restart.
