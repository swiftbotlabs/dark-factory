# Decisions

## D1. Stage 1 token-body spelling
- **Stage:** 1
- **Decision:** `POST /tokens` accepts exactly one of `role`, `feed`, `scanner`, or `team_id` plus `token` and `day`; anything else (including zero selectors) is `422 validation_failed`. Basis: R1.39/R1.57.

## D2. Stage 1 check order (R1.41)
- **Stage:** 1
- **Decision:** For mutation endpoints with path ids, order is: token → permission (role) → path id format → path id existence → body → idempotency key → stale_time → state. So a known-but-forbidden token on an unknown deployment returns 403 forbidden, not 404 not_found.
