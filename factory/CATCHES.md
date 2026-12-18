# Catches

## C1 — S1-A1 quarter harness discarded carried-forward upgrades

- **Found by:** Foreman review of revision `30ee5b5722ac22d66d3939958d95a632a570cdce`.
- **Where:** `stage-1/measurements/harness.py:161-229`, especially lines 207-209.
- **Requirement:** R1.111 — “A quarter's loss is the sum, over its days, of the weights of the exposures that hold once that day's plan has been carried out.”
- **Defect:** The harness reconstructed `current_versions` from the original deployment scans on every simulated day. Upgrades carried out on an earlier day therefore vanished before the next day's loss was calculated, so the reported quarter loss did not represent the post-plan state carried forward.
- **Fix:** Restore the versions after each day's plan as the next day's starting state and add a regression test proving an upgrade on one day affects loss on later days.
- **Fixed by:** Analyst revision `1f8a5a41aac7e70f822c3a481466a9f82015c56f`; verified by Foreman with `python3 -m pytest -q stage-1/tests/test_policy.py` → `40 passed in 0.04s`.

## C2 — S1-B1 server crashes on 422 error responses

- **Found by:** Foreman run of the committed service `0b67eed4283f35e64f2e0959beb3bba97873ce57` (local uvicorn on a private port).
- **Where:** `stage-1/app/main.py` error handlers (lines 20-60) and `stage-1/app/main.py:148-151` stale-time path.
- **Requirement:** R1.37 — “Errors are `{"error": {"code": "<code>", "message": "<text>"}}` with the status given in this document.” R1.19 — per-request timeout 1 s (a crashed connection answers nothing).
- **Defect:** Requests that produce `422 validation_failed` (for example a scan whose package/version is not released, or a duplicate package) make uvicorn log `RuntimeError: Response content longer than Content-Length` and close the connection instead of returning the error envelope. The same crash occurs on `409` responses produced by the same code path.
- **Expected:** Every error status returns `{"error": {"code": ..., "message": ...}}` with the status given in the specification and the connection stays alive; no ASGI exception is raised.
