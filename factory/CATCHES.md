# Catches

## C1 — S1-A1 quarter harness discarded carried-forward upgrades

- **Found by:** Foreman review of revision `30ee5b5722ac22d66d3939958d95a632a570cdce`.
- **Where:** `stage-1/measurements/harness.py:161-229`, especially lines 207-209.
- **Requirement:** R1.111 — “A quarter's loss is the sum, over its days, of the weights of the exposures that hold once that day's plan has been carried out.”
- **Defect:** The harness reconstructed `current_versions` from the original deployment scans on every simulated day. Upgrades carried out on an earlier day therefore vanished before the next day's loss was calculated, so the reported quarter loss did not represent the post-plan state carried forward.
- **Fix:** Restore the versions after each day's plan as the next day's starting state and add a regression test proving an upgrade on one day affects loss on later days.
- **Fixed by:** Analyst revision `1f8a5a41aac7e70f822c3a481466a9f82015c56f`; verified by Foreman with `python3 -m pytest -q stage-1/tests/test_policy.py` → `40 passed in 0.04s`.
