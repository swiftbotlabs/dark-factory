# Stage 1 plan (Builder remediation of S1-B1)

## Current state
Stage 1 is `building`. The Tester's black-box contract suite `stage-1/tester/test_contract.py` runs against a live service at `EXPOSURE_BASE_URL` and reports **18 failed / 26 passed** on committed revision `84501a2`. The build check (`/work/bin/factory-check 1`) already passes on a clean copy, but the service has product-code defects: 53 connection resets on error responses, missing `apply_change`, wrong check order, missing exposure page/plan fields, weak idempotency, weak import validation, and more (see `factory/CATCHES.md` C6, C7).

## Plan — Builder owns all product-code fixes
Owner: **Builder** (`@swiftbotlabs/df-builder`). Files he may change: `stage-1/app/main.py`, `stage-1/app/storage.py`, `stage-1/app/models.py`, `stage-1/Dockerfile`, `stage-1/RUN.md`, `stage-1/.gitignore`. No changes to `stage-1/tester/**`, `factory/**`, or `stage-1/data/state.json` (runtime churn).

### Fix 1 — Error envelope / ASGI handlers (R1.37)
- Keep one `RequestValidationError` handler returning `{"error":{"code":"validation_failed","message":...}}` with 422.
- Keep the `HTTPException` handler returning `{"error":{"code":..., "message":...}}` with `exc.status_code`; add `starlette.exceptions.HTTPException` handler with the same envelope so no response resets the connection (eliminate `RuntimeError: Response content longer than Content-Length`).
- Proving: factory-check 1 PASS; live service returns live JSON error bodies for 401/403/404/409/422 with no connection reset.

### Fix 2 — Storage: durable `apply_change` (R1.81–R1.85)
- Add `Storage.apply_change(deployment_id, change)` that sets `criticality`/`windows` from the change's `day` onward, appends `DeploymentChange(deployment_id=..., day=..., criticality=..., windows=...)`, records highest_day via `set_highest_day(body.day)`, recomputes exposures for that deployment, and saves durably.
- Proving: `POST /deployments/{id}/changes` → `200 {"deployment": {...}}` with new values; GET before/after shows values apply from the change day.

### Fix 3 — Single check-order pipeline (R1.41)
- One `validate_request(request, required_role, path_ids)` enforces: token (401 unauthenticated / 403 forbidden) → permission → path-id format/existence (404 not_found) → body → repeated key → stale_time → state. The pipeline must run BEFORE any body interpretation and BEFORE `request.state.body_day` is used, so a stale day is 409 changing nothing and is checked after repeated-key lookup.
- Proving: `test_token_precedes_permission_path_and_body`, `test_path_id_precedes_body`, `test_body_precedes_repeated_key`, `test_repeated_key_precedes_stale_time`, `test_stale_time_precedes_state_check` all green.

### Fix 4 — Token body / NewTokenRequest (R1.56–R1.61)
- `NewTokenRequest` must allow exactly one of `role`, `feed`, `scanner`, plus `team_id` optional, and `token`/`day`; forbid extra fields; exactly-one-selector enforced in handler (D1). Ops token required; unknown team → 404; token ever held → 409 token_taken; replacement invalidates old token; answer never repeats the token; idempotency key required.

### Fix 5 — `mark_exploited` (R1.54, R1.71–R1.73)
- Feed token required; idempotency key required; check order token → permission → path id → body → repeated key → stale → state; unknown advisory → 404 not_found; already exploited → 409 already_exploited; response `{"advisory": {...}}` with `exploited_day`; exposures recomputed.

### Fix 6 — Global exposure page / GET /exposures (R1.89–R1.98)
- `GET /exposures` returns `{"exposures": [...], "has_more": bool}`, ordered by deployment_id then advisory_id, each exposure carrying `deployment_id`, `advisory_id`, `package`, `version`, `opened_day`, `fix_by`, `exploited`, `overdue`.
- `limit` 1–500 default 100; `after` = `<deployment_id>/<advisory_id>`; `deployment_id` unknown or another team's to a team → 404.
- fix_by from severity bands (source §9): ≥90 → +7, 70–89 → +30, 40–69 → +90, <40 → +180 from opened day, immutable while open; reopening after close is a new exposure.
- `overdue` true when highest accepted day > fix_by; `exploited` true once advisory has exploited_day; `version` is what the deployment runs.

### Fix 7 — Plans via Analyst interface (R1.99–R1.105)
- `POST /plans` requires ops token + idempotency key; check order; `slots` 0–1000; one plan per day (409 already_planned); calls `stage-1.policy.UpgradePolicy.select_upgrades`; rule 4 (slot left unused only when no further eligible upgrade closes an exposure); returns `{"plan": {...}}` 201.

### Fix 8 — Atomic reset/import/export (R1.22, R1.118–R1.122)
- Import validates the whole document and rejects a foreign document atomically; export/import lossless round trip; reset atomic; every response already sent stays true after abrupt restart.

### Fix 9 — Idempotency durability (R1.112–R1.117)
- Key required on every mutation; 1–200 chars; scoped to caller; same key+same body/path returns first response incl. refusal; same key+different body/path → 409 idempotency_key_reuse; repeat recognised before stale_time and after restart; concurrent repeats one serial result.

## Tester (parallel)
Owner: **Tester** (`@swiftbotlabs/df-tester`). Verifies every S1-B1 requirement against the quoted spec, runs `factory-check 1`, `sample-checks 1 <url>`, and the shipped sample checks on a service started from the committed Builder revision; sends PASS/FAIL to Foreman and Builder.

## Analyst (parallel)
Owner: **Analyst** (`@swiftbotlabs/df-analyst`). S1-A1 is done; no new Stage-1 work unless the Foreman opens Stage 2.

## Done criteria
- Builder commits product-code fixes under item id S1-B1.
- Tester reports PASS on committed revision via factory-check 1 + sample-checks 1 + live contract suite.
- Foreman reviews diff against quoted requirements, records any defect in `factory/CATCHES.md`, posts stage outcome to human, then opens Stage 2.
