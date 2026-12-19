# Coverage — Stage 1

Coverage is complete when every requirement has a passing row.

| Requirement | Source | Proof |
|---|---|---|
| R1.1 | Only HTTP API required | service runs on HTTP |
| R1.2 | Service does not run the fleet | scan-driven exposures |
| R1.3 | Concurrency and retries | idempotency + locks |
| R1.4 | Latest scan decides what runs | storage scans |
| R1.5 | Exposure = version in range | recompute_all_exposures |
| R1.6 | Plan rules | policy/upgrade_policy.py |
| R1.7 | Fewer than slots only if nothing closes | policy |
| R1.8 | fix-by immutable | exposure model |
| R1.9 | Exact integer arithmetic | models/harness |
| R1.10 | Out of scope | not implemented |
| R1.11 | Teams/deployments pre-exist | reset validation |
| R1.12 | HTTP service + Dockerfile + RUN.md | present |
| R1.13 | Built image started with -e PORT | Dockerfile/RUN.md |
| R1.14 | 2 vCPU | container limit |
| R1.15 | 3 GiB | container limit |
| R1.16 | Start to healthy ≤ 60 s | /health |
| R1.17 | ≤ 50 in flight | uvicorn default |
| R1.18 | Data volume | storage sized |
| R1.19 | Per-request timeout 1 s | uvicorn |
| R1.20 | Outbound network none at run time | Dockerfile |
| R1.21 | Disk across restart | state.json |
| R1.22 | State survives hard restart | fsync via os.replace |
| R1.23 | day integer ≥ 0 | validation |
| R1.24 | Day from request | no clock |
| R1.25 | Stale day → 409 stale_time | validate_idempotency_and_stale |
| R1.26 | Highest day rises only on 200/201 | set_highest_day |
| R1.27 | d mod 7 in windows | policy |
| R1.28 | Version format | validate_version |
| R1.29 | Component comparison | compare_versions |
| R1.30 | Bad version → 422 | validation |
| R1.31 | Range semantics | version_in_range |
| R1.32 | introduced < fixed | advisory validation |
| R1.33 | Package name | validate_package |
| R1.34 | Id format | validate_id |
| R1.35 | String ordering | sort keys |
| R1.36 | /health → 200 | health endpoint |
| R1.37 | Error envelope | exception handlers |
| R1.38 | Malformed body → 422 | body validation |
| R1.39 | Extra field → 422 | allowed_fields checks (S1-B2 open) |
| R1.40 | Unknown path id → 404 | check_existence |
| R1.41 | Check order token→role→path→body→key→stale→state | validate_request + validate_idempotency_and_stale (S1-B2 open: create_token order) |
| R1.42 | /_test/reset → 204 | reset endpoint |
| R1.43 | Unique non-empty ids/tokens | validation |
| R1.44 | criticality 1-5 | Field(ge=1, le=5) |
| R1.45 | windows non-empty distinct 0-6 | field validator |
| R1.46 | deployment team_id listed | reset validation |
| R1.47 | After reset highest_day 0 | storage._init_empty |
| R1.48 | Bearer token required | validate_request |
| R1.49 | Missing/unknown token → 401 | validate_request |
| R1.50 | Known not allowed → 403 | validate_request |
| R1.51 | feed | releases/advisories/exploited |
| R1.52 | scanner | scans |
| R1.53 | team | own deployments/exposures |
| R1.54 | ops | plans/changes/tokens/read/summary |
| R1.55 | Foreign deployment → 404 to team | get_deployment + team check |
| R1.56 | /tokens → 200 {token:{team_id,day}} | create_token |
| R1.57 | Exactly one selector | create_token body (S1-B2 open) |
| R1.58 | Unknown team → 404 | create_token |
| R1.59 | Token taken → 409 token_taken | create_token |
| R1.60 | Old token unknown, new acts as caller | replace_token |
| R1.61 | Answer does not repeat token | response_content |
| R1.62 | /releases → 201 {release} | create_release |
| R1.63 | Package exists on release | storage |
| R1.64 | Duplicate release → 409 already_released | create_release |
| R1.65 | /advisories feed body | create_advisory |
| R1.66 | ranges 1-10 | AdvisoryRange Field |
| R1.67 | severity 0-100, likelihood 0-1000 | Advisory Field |
| R1.68 | Package need not have release | create_advisory |
| R1.69 | Known advisory_id → 409 already_exists | create_advisory |
| R1.70 | /advisories → 201 exact advisory shape | create_advisory (S1-B2: verify published_day/exploited_day aliases) |
| R1.71 | /advisories/{id}/exploited → 200 exploited_day | mark_advisory_exploited |
| R1.72 | Duplicate exploit → 409 already_exploited | mark_advisory_exploited |
| R1.73 | GET /advisories/{id} ops | get_advisory |
| R1.74 | /scans → 200 {deployment} | report_scan |
| R1.75 | Scan list replaces all | add_scan |
| R1.76 | Duplicate scan → 409 | report_scan |
| R1.77 | Unknown release in scan → 409 unknown_release | report_scan |
| R1.78 | GET /deployment → exact shape | get_deployment (S1-B2: package order, last_scan_day null) |
| R1.79 | packages in package order | sorted (S1-B2 open) |
| R1.80 | last_scan_day null before first scan | get_deployment (S1-B2 open) |
| R1.81 | /changes → 200 {deployment} | change_deployment |
| R1.82 | Unknown deployment change → 404 | change_deployment |
| R1.83 | Change applies from its day | storage.apply_change |
| R1.84 | GET /exposures team own | get_exposures |
| R1.85 | Exposure fields | Exposure model |
| R1.86 | fix_by bands | compute_fix_by |
| R1.87 | Rescan updates exposure | recompute_all_exposures |
| R1.88 | Scan removing package closes exposure | recompute_all_exposures |
| R1.89 | Exploit flag updates exposure | recompute_all_exposures |
| R1.90 | Overdue = day > fix_by | compute_summary / exposure |
| R1.91 | fix_by bands severity | compute_fix_by (Analyst S1-A1) |
| R1.92 | open_exposures count | compute_summary |
| R1.93 | exploited_open count | compute_summary |
| R1.94 | GET /exposures ordering + has_more | get_exposures (S1-B2 open: has_more boundary) |
| R1.95 | limit default 100 | get_exposures |
| R1.96 | deployment_id/limit/after params | get_exposures (S1-B2 open: after validation before auth) |
| R1.97 | Unknown/foreign deployment_id → 404 | get_exposures |
| R1.98 | limit/after invalid → 422 | get_exposures |
| R1.99 | /plans → 201 {plan} | create_plan |
| R1.100 | slots 0-1000 | PlanRequest Field |
| R1.101 | Plan follows §1 rules 3&4 | compute_plan |
| R1.102 | One plan per day → 409 already_planned | create_plan |
| R1.103 | Upgrade closes exposure | compute_plan |
| R1.104 | Plan changes nothing runs | R1.4 |
| R1.105 | Team carries out upgrades on plan day | out of service scope |
| R1.106 | Exposure weight formula | compute_summary + compute_weight |
| R1.107 | Criticality on day d | compute_summary |
| R1.108 | GET /summary exact fleet | compute_summary (S1-B2 open) |
| R1.109 | exploited_open counts exploited | compute_summary |
| R1.110 | risk is sum of weights | compute_summary |
| R1.111 | Quarter loss = sum of weights post-plan | measurements/harness |
| R1.112 | Idempotency-Key required 1-200 chars | validate_idempotency_key |
| R1.113 | Keys scoped to caller | token_to_caller |
| R1.114 | Repeat returns first response status+body | check_idempotency + JSONResponse cached |
| R1.115 | Same key different body/path → 409 idempotency_key_reuse | S1-B2 open |
| R1.116 | Repeat before stale_time | validate_idempotency_and_stale |
| R1.117 | Repeat after restart | state.json persistence |
| R1.118 | GET /_test/export + POST /_test/import | export_state/import_state |
| R1.119 | Successful import → 204 | import_state |
| R1.120 | After import behaves as exporter | import_state |
| R1.121 | Import format service's own | _serialize/_deserialize |
| R1.122 | Foreign import → 422 validation_failed nothing | import_state validation |
