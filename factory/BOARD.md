# Stage 1 board

State values: `open`, `building`, `review`, `done`.

## S1-B1 — Builder skeleton and core persistence

- **State:** building
- **Owner:** Builder
- **Requirements:** R1.1–R1.49, R1.53–R1.64, R1.71–R1.85, R1.103–R1.122
- **Files:** `stage-1/Dockerfile`, `stage-1/RUN.md`, `stage-1/.gitignore`, `stage-1/app/**`, `stage-1/tests/**` (Builder-owned core tests only)
- **Scope:** Build the HTTP entry point, one durable storage layer, validation/error and check-order pipeline, authorization, reset/import/export, releases, advisories, scans, deployment changes, plans, exposures, summary, and idempotency. Define stable interfaces consumed by the Analyst's policy module.
- **Proving command:** `/work/bin/factory-check 1 && /work/bin/sample-checks 1 <url>` (Tester runs against committed revision); Builder-local proof: `pytest -q stage-1/tests` plus clean container startup on a private port.

## S1-A1 — Analyst plan policy and measurable baseline

- **State:** review (C9 corrections verified on revision `35a3a6c583f72ca26d0a93650ab786dbe58e0a6c`; the required 180-day, 300-deployment, 600-advisory measurement completed with deterministic baseline/policy results and is awaiting the Tester's independent verdict)
- **Owner:** Analyst
- **Requirements:** R1.3, R1.5–R1.8, R1.17–R1.20, R1.100–R1.111
- **Files:** `stage-1/policy/**`, `stage-1/measurements/**`, `stage-1/tests/test_policy.py` (Analyst-owned tests only)
- **Scope:** Implement a deterministic upgrade-selection policy behind a stated pure interface; implement a local measurement harness that compares service loss to the source §14 baseline over seeded quarters without product code importing the simulator. No changes to service or storage files.
- **Proving command:** `pytest -q stage-1/tests/test_policy.py` and a measured quarter command defined in `stage-1/measurements/README` or `RUN.md`; performance evidence must show 50 concurrent requests and 300-deployment/600-advisory volume within the limits.

## S1-A2 — Analyst full-volume and timing measurement

- **State:** building
- **Owner:** Analyst
- **Requirements:** R1.6–R1.9, R1.18, R1.91, R1.106–R1.107, R1.111
- **Files:** `stage-1/measurements/**`, `stage-1/tests/test_policy.py` (Analyst-owned tests only)
- **Scope:** Extend the measurement instrument to exercise 300 deployments with 30 packages each, 600 advisories, and 180 days; record deterministic policy-vs-baseline loss for at least five seeds and evidence for the 1 s normal-request and 10 s reset/import budgets. This is a measuring instrument only; product code must not import it.
- **Proving command:** `python3 -m pytest tester/test_analyst_contract.py -q --tb=line && python3 -m pytest tests/test_policy.py -q --tb=line && python3 -m measurements.harness --quarters 5 --deployments 300 --advisories 600 --days 180 --slots 50 --seed 42` (from `stage-1/`).

## Review and test routing

- **Tester:** verify every S1-B1 and S1-A1 item against the quoted requirements, including validation shape/order, concurrent and repeated requests, restart durability, and plan rule 4. Send PASS/FAIL to Foreman and the item owner.
- **Foreman:** review each PASS diff against the quoted requirements; record defects in `factory/CATCHES.md`; approve only after a committed revision passes the build check and shipped sample checks.
