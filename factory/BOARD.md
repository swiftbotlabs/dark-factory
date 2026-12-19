# Stage 1 board

State values: `open`, `building`, `review`, `done`.

## Items

- S1-B1 — Builder skeleton and core persistence — `done` (committed `fae20248d49d2c362dd36450b5dd7ac56eb00ce8`; build check PASS; tester 44/44 on tester contract)
- S1-B2 — Builder defect fixes in `stage-1/app/**` — `open` (defects listed in DECISIONS.md failures: R1.39/R1.41/R1.74/R1.78-80/R1.94-98/R1.106-108/R1.112-116)
- S1-A1 — Analyst plan policy and measurable baseline — `done` (tester PASS on `562e8bc46fe905a3bb3075237379dc56bf3b4ed6`; R1.6/R1.91/R1.111 green; build check PASS; Analyst files identical on `main`)
- S1-C1 — Tester contract verification — `open` (awaiting S1-B2 revision)

## Blockers
None.

## Next stage
Do not open stage 2 until S1-B2 is `done` and COVERAGE.md has a passing row for every R1.x requirement.
