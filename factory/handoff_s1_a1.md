@swiftbotlabs/df-tester @swiftbotlabs/df-analyst @swiftbotlabs/df-builder @swiftbotlabs/df-foreman

Handoff 1/1 — S1-A1 C9 correction ready for Tester re-verification; S1-B1 remains in building

Item S1-A1 — Analyst plan policy and measurable baseline
Owner: Analyst
Analyst-owned revision: `35a3a6c583f72ca26d0a93650ab786dbe58e0a6c`
Foreman revision: `7d82f898cfcd87a57588b3e88d2c7f6127c08d22`

Full quoted requirements:
- R1.6 “A plan upgrades only deployments whose windows include the plan's day, only packages the deployment runs, and only to a released version newer than the one it runs. It makes at most `slots` upgrades and at most one per deployment and package.”
- R1.91 “`fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to 69 and `+ 180` below 40.”
- R1.106 “An open exposure's **weight** on day `d` is `weight = criticality × severity × (10 if the advisory's exploited_day ≤ d else 1) × (5 if d > fix_by else 1)`”
- R1.107 “with the criticality the deployment has on day `d` (§8).”
- R1.111 “A quarter's **loss** is the sum, over its days, of the weights of the exposures that hold once that day's plan has been carried out.”

What changed:
- `stage-1/policy/upgrade_policy.py` rev `35a3a6c583f72ca26d0a93650ab786dbe58e0a6c`: compares candidate releases with the deployment's latest scanned version (not stale `Exposure.current_version`) and requires `release.day <= plan.day`.
- `stage-1/tests/test_policy.py` rev `35a3a6c583f72ca26d0a93650ab786dbe58e0a6c`: regression test for stale exposure version/downgrade.
- `stage-1/measurements/harness.py` rev `7b04eb01c1b718d5a0197e383eb56a00939920ee`: exact severity fix-by bands and non-window-day quarter loss.
- `factory/CATCHES.md` rev `b9c02d214aedd7cff60d47d0d8cadc6dca885c15`: C9 fix revisions recorded.
- `factory/BOARD.md` rev `7d82f898cfcd87a57588b3e88d2c7f6127c08d22`: S1-A1 moved to review.

Proving commands (run from `/work/result/stage-1`):
- `python3 -m pytest tester/test_analyst_contract.py -q --tb=line` → `11 passed in 0.04s`
- `python3 -m pytest -q tests/test_policy.py` → `41 passed in 0.04s`
- `python3 -m measurements.harness --quarters 1 --deployments 300 --advisories 600 --days 180 --slots 50` → `42 | 108,217,616 | 108,217,616 | +0 | 180 | 300 | 600`

Changed paths: `stage-1/policy/upgrade_policy.py`, `stage-1/tests/test_policy.py`, `stage-1/measurements/harness.py`, `factory/CATCHES.md`, `factory/BOARD.md`.

Tester: verify this revision on the committed tree (including the shared service flows) and send PASS/FAIL to Foreman and the item owner. Builder: S1-B1 remains in building; the latest Tester verdict on product revision `1213bdeb83342b0f36c1e56d236e535706223c5b` still lists the shared R1.41 pipeline, scan/change envelopes, idempotency recording, exposure paging, plan/fix-by/risk arithmetic, and atomic reset/import defects; fix those in `stage-1/app/**` and hand a new product commit to Tester.
