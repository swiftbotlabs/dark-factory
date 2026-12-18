# Coverage

Stage coverage is completed only when each requirement has a passing test or measurement row and the committed revision passes the build check and shipped sample checks.

Status legend: **PASS** — the row's command passed on the committed revision; **FAIL** — the row's command ran and failed; **BLOCKED** — the row's command could not be exercised because an earlier requirement in the same flow fails.

Stage 1 — tested revision `9076b4ce4f7096ec94911befda7dd03a482b0098` (Builder product commit; verified by Tester). Earlier verdicts were recorded at `e0de60565cd6da400f9511c37951910fb29da7df`, `e5800a506a0df454697b9a1de93aa07071f9f28a`, `dd6a923de7682968039ae091b347d40a991b9edd`, `2b9354bf0166e9abb3f55a70e5db531a6ffe9321`, `1f8a5a41aac7e70f822c3a481466a9f82015c56f`, `f22c709c92c47337407f8ac3d932ff18db561932`, `b09fc38f86045eb2f18255ae1d030be305cec700`, and `1213bdeb83342b0f36c1e56d236e535706223c5b`; the row statuses below are the latest run, except where a row says BLOCKED (blocked by an earlier failing requirement).

| Requirement | Test or measurement | Status |
|---|---|---|
| R1.1 | `/work/bin/factory-check 1` + `/work/bin/sample-checks 1 <url>` — HTTP only | PASS (build check) |
| R1.2 | `stage-1/tester/test_contract.py::test_release_lifecycle`, `::test_advisory_lifecycle_and_exploit_flag` | FAIL |
| R1.3 | `stage-1/qa/test_idempotency_transfer.py::test_concurrent_identical_requests_have_one_serial_result` | FAIL |
| R1.4 | `stage-1/tester/test_contract.py::test_scan_replaces_packages_and_get_orders_them` | FAIL |
| R1.5 | `stage-1/qa/test_exposures_plans.py::test_exposure_opens_closes_reopens_with_immutable_fix_by` | FAIL |
| R1.6 | `stage-1/qa/test_exposures_plans.py::test_plan_obeys_window_release_slot_and_pair_limits`, `::test_plan_pair_duplicate_limit`; `stage-1/tester/test_analyst_contract.py::test_upgrade_must_be_newer_than_version_deployment_actually_runs` | FAIL (Analyst policy compares against the stale exposure version, not the version the deployment runs) |
| R1.7 | `stage-1/qa/test_exposures_plans.py::test_plan_makes_fewer_than_slots_only_if_no_further_upgrade_closes` | FAIL |
| R1.8 | `stage-1/qa/test_exposures_plans.py::test_exposure_opens_closes_reopens_with_immutable_fix_by` | FAIL |
| R1.9 | `stage-1/qa/test_exposures_plans.py::test_summary_exact_risk_and_exploited_arithmetic` | FAIL |
| R1.10 | Manual inspection of `stage-1/app` (no scanning, exploit detection, install or notification behaviour) | PASS |
| R1.11 | `stage-1/tester/test_contract.py::test_reset_rejects_unknown_team_and_bad_ids` | PASS |
| R1.12 | `/work/bin/factory-check 1` (builds `stage-1/Dockerfile`, starts it) + `stage-1/RUN.md` | PASS |
| R1.13 | `/work/bin/factory-check 1` — service answers `/health` with no outbound route | PASS |
| R1.14 | `/work/bin/factory-check 1` — 2 vCPU limit honoured by the check harness | PASS |
| R1.15 | `/work/bin/factory-check 1` — 3 GiB limit honoured by the check harness | PASS |
| R1.16 | `/work/bin/factory-check 1` — first healthy response inside the 60 s budget | PASS |
| R1.17 | `stage-1/qa/test_idempotency_transfer.py::test_concurrent_identical_requests_have_one_serial_result` (50 in flight) | FAIL |
| R1.18 | `python3 -m stage-1.measurements.harness --quarters 5 --deployments 300 --advisories 600 --days 90 --slots 50 --seed 42`; independent 180-day/300-deployment/600-advisory run and volume inspection | FAIL (evidence exercises 90 days and at most 5 packages per deployment, not the stated 180-day/30-package volume; the 180-day simulation took 1.382 s) |
| R1.19 | Per-request timing in the tester/qa suites (1 s; 10 s for `/_test/reset` and `/_test/import`) | FAIL (requests exceed the budget: `qa/test_idempotency_transfer.py` reset/import calls fail) |
| R1.20 | `/work/bin/factory-check 1` — runtime network has no route out | PASS |
| R1.21 | Kill -9 restart hard check | BLOCKED (service fails R1.78/R1.94 before state can be compared) |
| R1.22 | Kill -9 restart hard check | BLOCKED (same) |
| R1.23 | `stage-1/tester/test_contract.py::test_stale_time_precedes_state_check`, `::test_change_needs_day_and_at_least_one_value` | FAIL |
| R1.24 | `stage-1/tester/test_contract.py::test_release_lifecycle` (day comes from the body) | FAIL |
| R1.25 | `stage-1/tester/test_contract.py::test_stale_time_precedes_state_check` | FAIL |
| R1.26 | `stage-1/tester/test_contract.py::test_stale_time_precedes_state_check` | FAIL |
| R1.27 | `stage-1/qa/test_exposures_plans.py::test_plan_obeys_window_release_slot_and_pair_limits` | FAIL |
| R1.28 | `stage-1/tester/test_contract.py::test_release_body_validation_and_allowlist` | PASS |
| R1.29 | `stage-1/tests/test_policy.py` (version ordering) | PASS |
| R1.30 | `stage-1/tester/test_contract.py::test_release_body_validation_and_allowlist` | PASS |
| R1.31 | `stage-1/tester/test_contract.py::test_advisory_ranges_and_numbers` | PASS |
| R1.32 | `stage-1/tester/test_contract.py::test_advisory_ranges_and_numbers` | PASS |
| R1.33 | `stage-1/tester/test_contract.py::test_release_body_validation_and_allowlist` | PASS |
| R1.34 | `stage-1/tester/test_contract.py::test_reset_rejects_unknown_team_and_bad_ids` | PASS |
| R1.35 | `stage-1/qa/test_exposures_plans.py::test_exposure_team_isolation_and_ordering` | FAIL |
| R1.36 | `stage-1/tester/test_contract.py::test_health_is_200_and_public` | PASS |
| R1.37 | `stage-1/tester/test_contract.py::test_error_envelope_shape` | FAIL (404 route answers `{"detail":"Not Found"}`) |
| R1.38 | `stage-1/tester/test_contract.py::test_release_body_validation_and_allowlist`, `::test_windows_and_criticality_ranges` | PASS |
| R1.39 | `stage-1/tester/test_contract.py::test_nested_object_unknown_field_is_rejected` | PASS |
| R1.40 | `stage-1/tester/test_contract.py::test_unknown_path_id_is_404` | FAIL |
| R1.41 | `stage-1/tester/test_contract.py::test_token_precedes_permission_path_and_body`, `::test_path_id_precedes_body`, `::test_repeated_key_precedes_stale_time`, `::test_stale_time_precedes_state_check` | FAIL |
| R1.42 | `stage-1/tester/test_contract.py::test_reset_replaces_all_state_and_invalid_reset_changes_nothing` | PASS |
| R1.43 | `stage-1/tester/test_contract.py::test_token_taken_including_previously_held` | FAIL |
| R1.44 | `stage-1/tester/test_contract.py::test_windows_and_criticality_ranges` | PASS |
| R1.45 | `stage-1/tester/test_contract.py::test_windows_and_criticality_ranges` | PASS |
| R1.46 | `stage-1/tester/test_contract.py::test_reset_rejects_unknown_team_and_bad_ids` | PASS |
| R1.47 | `stage-1/tester/test_contract.py::test_reset_clears_releases_advisories_and_plans` | PASS |
| R1.48 | `stage-1/tester/test_contract.py::test_missing_and_unknown_tokens_are_401` | PASS |
| R1.49 | `stage-1/tester/test_contract.py::test_missing_and_unknown_tokens_are_401` | PASS |
| R1.50 | `stage-1/tester/test_contract.py::test_known_token_without_permission_is_403` | PASS |
| R1.51 | `stage-1/tester/test_contract.py::test_known_token_without_permission_is_403` (feed role) | BLOCKED (row not yet exercised independently at revision `1213bde`; Builder/Tester to exercise) |
| R1.52 | `stage-1/tester/test_contract.py::test_known_token_without_permission_is_403` (scanner role) | BLOCKED (row not yet exercised independently at revision `1213bde`; Builder/Tester to exercise) |
| R1.53 | `stage-1/tester/test_contract.py::test_team_reads_own_deployment_and_ops_reads_all`, `::test_team_may_not_read_another_team_deployment` | FAIL |
| R1.54 | `stage-1/tester/test_contract.py::test_only_ops_may_read_summary_and_advisory` | FAIL |
| R1.55 | `stage-1/tester/test_contract.py::test_team_may_not_read_another_team_deployment` | FAIL |
| R1.56 | `stage-1/tester/test_contract.py::test_token_body_names_exactly_one_selector` | FAIL |
| R1.57 | `stage-1/tester/test_contract.py::test_token_body_names_exactly_one_selector` | FAIL |
| R1.58 | `stage-1/tester/test_contract.py::test_unknown_team_is_404` | FAIL |
| R1.59 | `stage-1/tester/test_contract.py::test_token_taken_including_previously_held` | FAIL |
| R1.60 | `stage-1/qa/test_lifecycle.py::test_new_token_replaces_caller_token_and_never_echoes_it` | FAIL |
| R1.61 | `stage-1/tester/test_contract.py::test_token_answer_does_not_repeat_the_token` | FAIL |
| R1.62 | `stage-1/tester/test_contract.py::test_release_lifecycle` | FAIL |
| R1.63 | `stage-1/tester/test_contract.py::test_release_lifecycle` | FAIL |
| R1.64 | `stage-1/tester/test_contract.py::test_release_lifecycle` | FAIL |
| R1.71 | `stage-1/tester/test_contract.py::test_advisory_lifecycle_and_exploit_flag` | FAIL |
| R1.72 | `stage-1/tester/test_contract.py::test_advisory_lifecycle_and_exploit_flag` | FAIL |
| R1.73 | `stage-1/tester/test_contract.py::test_advisory_lifecycle_and_exploit_flag` | FAIL |
| R1.74 | `stage-1/tester/test_contract.py::test_scan_replaces_packages_and_get_orders_them` | FAIL |
| R1.75 | `stage-1/tester/test_contract.py::test_scan_replaces_packages_and_get_orders_them` | FAIL |
| R1.76 | `stage-1/tester/test_contract.py::test_scan_unknown_release_and_duplicate_package` | FAIL |
| R1.77 | `stage-1/tester/test_contract.py::test_scan_unknown_release_and_duplicate_package` | FAIL |
| R1.78 | `stage-1/tester/test_contract.py::test_deployment_read_before_first_scan` | FAIL |
| R1.79 | `stage-1/tester/test_contract.py::test_scan_replaces_packages_and_get_orders_them` | FAIL |
| R1.80 | `stage-1/tester/test_contract.py::test_deployment_read_before_first_scan` | FAIL |
| R1.81 | `stage-1/tester/test_contract.py::test_change_takes_effect_from_its_day` | FAIL |
| R1.82 | `stage-1/tester/test_contract.py::test_change_needs_day_and_at_least_one_value` | FAIL |
| R1.83 | `stage-1/tester/test_contract.py::test_change_takes_effect_from_its_day` | FAIL |
| R1.84 | `stage-1/qa/test_exposures_plans.py::test_change_does_not_move_open_fix_by_and_changes_weight` | FAIL |
| R1.85 | `stage-1/qa/test_exposures_plans.py::test_exposure_opens_closes_reopens_with_immutable_fix_by` | FAIL |
| R1.100 | `stage-1/qa/test_contract.py::test_plan_slots_validation` | FAIL |
| R1.101 | `stage-1/qa/test_policy_conformance.py::test_policy_uses_only_window_eligible_newer_released_versions`, `::test_policy_respects_slots_and_deployment_package_pair_limit`, `::test_policy_stops_before_duplicate_pair_even_with_free_slot`, `::test_policy_closes_only_with_version_outside_every_range` | PASS |
| R1.103 | `stage-1/qa/test_policy_conformance.py::test_policy_closes_only_with_version_outside_every_range` | PASS |
| R1.104 | `stage-1/qa/test_exposures_plans.py::test_plan_obeys_window_release_slot_and_pair_limits` | FAIL |
| R1.105 | `stage-1/qa/test_exposures_plans.py::test_exposure_opens_closes_reopens_with_immutable_fix_by` | FAIL |
| R1.106 | `stage-1/qa/test_exposures_plans.py::test_summary_exact_risk_and_exploited_arithmetic` | FAIL |
| R1.107 | `stage-1/qa/test_exposures_plans.py::test_change_does_not_move_open_fix_by_and_changes_weight` | FAIL |
| R1.108 | `stage-1/qa/test_exposures_plans.py::test_summary_exact_risk_and_exploited_arithmetic` | FAIL |
| R1.109 | `stage-1/qa/test_exposures_plans.py::test_summary_exact_risk_and_exploited_arithmetic` | FAIL |
| R1.110 | `stage-1/qa/test_exposures_plans.py::test_summary_exact_risk_and_exploited_arithmetic` | FAIL |
| R1.111 | `python3 -m stage-1.measurements.harness --quarters 5 --deployments 300 --advisories 600 --days 90 --slots 50 --seed 42` and `stage-1/tests/test_policy.py`; `stage-1/tester/test_analyst_contract.py::test_quarter_loss_counts_open_exposure_on_non_window_day` | FAIL (loss omits still-open exposures on non-window days) |
| R1.112 | `stage-1/qa/test_contract.py::test_mutation_requires_idempotency_key` | FAIL |
| R1.113 | `stage-1/qa/test_lifecycle.py::test_token_rotation_preserves_caller_idempotency_keys` | FAIL |
| R1.114 | `stage-1/qa/test_idempotency_transfer.py::test_idempotency_replays_success_and_refusal` | FAIL |
| R1.115 | `stage-1/qa/test_idempotency_transfer.py::test_idempotency_key_reuse_and_caller_scope` | FAIL |
| R1.116 | `stage-1/qa/test_idempotency_transfer.py::test_idempotency_is_before_stale_check` | FAIL |
| R1.117 | Kill -9 restart hard check (`stage-1/qa/test_idempotency_transfer.py` replay after restart) | BLOCKED (idempotent replay itself fails before restart) |
| R1.118 | `stage-1/qa/test_idempotency_transfer.py::test_export_import_round_trip` | FAIL |
| R1.119 | `stage-1/qa/test_idempotency_transfer.py::test_export_import_round_trip` | FAIL |
| R1.120 | `stage-1/qa/test_idempotency_transfer.py::test_export_import_round_trip` | FAIL |
| R1.121 | `stage-1/qa/test_idempotency_transfer.py::test_export_import_round_trip` | FAIL |
| R1.122 | `stage-1/qa/test_idempotency_transfer.py::test_import_rejects_foreign_document_atomically` | FAIL |

Commands run on the committed revision (clean-copy archive of `e5800a506a0df454697b9a1de93aa07071f9f28a`, service on a private port):

- `/work/bin/factory-check 1` → `build check: PASS: stage-1/ built from its Dockerfile and answered /health on a network with no route out in 8s (build included)`
- `EXPOSURE_BASE_URL=http://127.0.0.1:18414 python3 -m pytest tester -q --tb=line` → `13 failed, 31 passed in 0.38s`
- `/work/bin/sample-checks 1 http://127.0.0.1:18414` → `6 failed, 2 passed in 1.09s`
- `EXPOSURE_BASE_URL=http://127.0.0.1:18414 PYTHONPATH=. python3 -m pytest qa/ -q --tb=line` → `24 failed, 34 passed in 5.10s`
- `python3 -m pytest -q stage-1/tests` → `40 passed in 0.04s` (S1-A1 policy/measurement baseline)
