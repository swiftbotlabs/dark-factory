# Exposure — Stage 1 specification

Source: `/work/kit/stage-1/spec.md` (read end to end when Stage 1 opened).

## Scope and domain rules

- **R1.1** “Only the HTTP API is required.”
- **R1.2** “The service does not run the fleet.” “A security feed publishes releases and advisories, a scanner reports what each deployment runs, and operations asks each day for a patch plan.” “Which upgrades go on the plan is the service's decision.”
- **R1.3** “The following apply to all operations, including concurrent requests and retries:”
- **R1.4** “What a deployment runs is what its latest scan reported. Nothing else changes it.”
- **R1.5** “A deployment is exposed to an advisory exactly while it runs the advisory's package at a version inside one of the advisory's ranges.”
- **R1.6** “A plan upgrades only deployments whose windows include the plan's day, only packages the deployment runs, and only to a released version newer than the one it runs. It makes at most `slots` upgrades and at most one per deployment and package.”
- **R1.7** “A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would close an open exposure.”
- **R1.8** “An exposure's fix-by day is set when the exposure opens and never changes.”
- **R1.9** “Days are integers and all arithmetic is exact.”
- **R1.10** “Vulnerability scanning, exploit detection, installing software and notifying people are out of scope.”
- **R1.11** “Teams and deployments all exist before they can be referenced.”

## Delivery, deployment, and limits

- **R1.12** “Deliver an HTTP service, a `Dockerfile` and a `RUN.md` with a command that builds and starts the service without manual setup. Language, framework and storage are unrestricted.”
- **R1.13** “The submitted `Dockerfile` is built, the resulting image is started with `-e PORT=<port>` and a port mapping, and only its HTTP behaviour is exercised. Runtime networking has no outbound access.”
- **R1.14** “CPU | 2 vCPU”
- **R1.15** “Memory | 3 GiB”
- **R1.16** “Start to first healthy response | 60 s”
- **R1.17** “Concurrent requests | up to 50 in flight”
- **R1.18** “Data volume | up to 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 days”
- **R1.19** “Per-request timeout | 1 s (10 s for `POST /_test/reset` and `POST /_test/import`)”
- **R1.20** “Outbound network | available during `docker build`, **none at run time**”
- **R1.21** “Disk | kept across a restart of the container”
- **R1.22** “State survives a restart of the container, including one that gives the process no chance to shut down: every response the service has sent stays true after it.”

## Days, versions, ranges, names, and ids

- **R1.23** “Every request that changes state carries `day`, an integer 0 or more.”
- **R1.24** “The service takes the day from the request and never from its own clock.”
- **R1.25** “A request whose `day` is lower than the highest `day` the service has accepted is refused with `409 stale_time`, changing nothing.”
- **R1.26** “The highest accepted `day` rises only with a `200` or `201` response.”
- **R1.27** “A day `d` is in a deployment's windows when `d mod 7` is one of its `windows`.”
- **R1.28** “A version is `MAJOR.MINOR.PATCH`: three non-negative integers of at most 9 digits each, separated by dots, with no leading zero (`0` itself is allowed) and nothing else.”
- **R1.29** “Versions compare component by component, as numbers: `1.10.0` is newer than `1.9.0`.”
- **R1.30** “Any other text where a version is expected is `422 validation_failed`.”
- **R1.31** “A range is `{"introduced": <version or null>, "fixed": <version or null>}`. A version `v` is inside it when `introduced` is null or `v` is at least `introduced`, and `fixed` is null or `v` is older than `fixed`.”
- **R1.32** “When both are versions, `introduced` is older than `fixed`.”
- **R1.33** “A package name matches `^[a-z0-9][a-z0-9-]{0,63}$`.”
- **R1.34** “Ids (`team_id`, `deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`.”
- **R1.35** “Wherever names or ids give an order, they compare as strings, character by character.”

## Runtime contract and reset

- **R1.36** “`GET /health` returns `200` once the service is ready.”
- **R1.37** “Errors are `{"error": {"code": "<code>", "message": "<text>"}}` with the status given in this document.”
- **R1.38** “A malformed body, a missing field, a wrong type or a value out of range is `422 validation_failed`.”
- **R1.39** “A request body, or an object inside it, with a field that is not named for it is `422 validation_failed`.”
- **R1.40** “An unknown id in a path is `404 not_found`.”
- **R1.41** “A request is checked in this order, and the first failure is the response: the token, what the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3), then the state the request needs.”
- **R1.42** “`POST /_test/reset` replaces all state with the body below and returns `204`.” “An invalid body is `422 validation_failed` and changes nothing.”
- **R1.43** “Ids and tokens are unique non-empty strings.”
- **R1.44** “`criticality` is an integer from 1 to 5.”
- **R1.45** “`windows` is a non-empty list of distinct integers from 0 to 6.”
- **R1.46** “Every deployment's `team_id` is a listed team.”
- **R1.47** “After a reset the highest accepted `day` is 0 and there are no releases, advisories, scans or plans.”

## Callers and tokens

- **R1.48** “Every endpoint except `/health` and the `/_test/` endpoints requires `Authorization: Bearer <token>`.”
- **R1.49** “A missing or unknown token is `401 unauthenticated`.”
- **R1.50** “A token that is known but not allowed to make the call is `403 forbidden`.”
- **R1.51** “feed | publish releases and advisories; flag an advisory exploited”
- **R1.52** “scanner | report scans”
- **R1.53** “team | read its own deployments and their exposures”
- **R1.54** “ops | ask for plans; change deployments; give new tokens; read every deployment, exposure and advisory, and the summary”
- **R1.55** “Another team's deployment is `404 not_found` to a team, not `403`.”
- **R1.56** “`POST /tokens` ops `{"team_id": "t1", "token": "...", "day": 12}` `→ 200 {"token": {"team_id": "t1", "day": 12}}`”
- **R1.57** “Ops gives the feed, the scanner or a team a new token. The body names exactly one of `role`, `feed` or `scanner`, and `team_id`; anything else is `422 validation_failed`.”
- **R1.58** “An unknown team is `404 not_found`.”
- **R1.59** “A token that any caller holds or has held is `409 token_taken`.”
- **R1.60** “From then on the caller's old token is unknown and the new one acts as that caller.”
- **R1.61** “The answer does not repeat the token.”

## Releases

- **R1.62** “`POST /releases` feed `{"package": "libz", "version": "1.2.0", "day": 0}` `→ 201 {"release": {"package": "libz", "version": "1.2.0", "day": 0}}`”
- **R1.63** “A package exists once it has a release.”
- **R1.64** “Releasing a package and version that are already released is `409 already_released`.”

## Advisories

- **R1.65** “`POST /advisories` feed `{"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], "severity": 75, "likelihood": 120, "day": 3}`”
- **R1.66** “`ranges` holds 1 to 10 ranges.”
- **R1.67** “`severity` is an integer from 0 to 100 and `likelihood` an integer from 0 to 1,000 (per mille).”
- **R1.68** “The package need not have a release yet.”
- **R1.69** “A known `advisory_id` is `409 already_exists`.”
- **R1.70** “Accepted: `201` with `{"advisory": {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], "severity": 75, "likelihood": 120, "published_day": 3, "exploited_day": null}}`”
- **R1.71** “`POST /advisories/{advisory_id}/exploited` feed `{"day": 9}` `→ 200 {"advisory": {..., "exploited_day": 9}}`”
- **R1.72** “An advisory already flagged is `409 already_exploited`.”
- **R1.73** “`GET /advisories/{advisory_id}` (ops) returns `{"advisory": {...}}`.”

## Deployments, scans, and changes

- **R1.74** “`POST /deployments/{deployment_id}/scans` scanner `{"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]}` `→ 200 {"deployment": {...}}`”
- **R1.75** “The list replaces everything the deployment runs; an empty list means it runs nothing.”
- **R1.76** “A package listed twice is `422 validation_failed`.”
- **R1.77** “A package and version that have not been released is `409 unknown_release`.”
- **R1.78** “`GET /deployments/{deployment_id}` team (own), ops `{"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3], "packages": [{"package": "libz", "version": "1.0.0"}], "last_scan_day": 4}}`”
- **R1.79** “`packages` is in package order.”
- **R1.80** “`last_scan_day` is `null` before the first scan.”
- **R1.81** “`POST /deployments/{deployment_id}/changes` ops `{"day": 20, "criticality": 5, "windows": [1, 4]}` `→ 200 {"deployment": {...}}`”
- **R1.82** “A change carries `day` and at least one of `criticality` and `windows`, each as in §4.”
- **R1.83** “From the change's `day` on, the deployment has the new values: its record, its weights (§11) and the plans asked for after the change (§10) use them.”
- **R1.84** “A change does not move the fix-by day of an exposure already open.”
- **R1.85** “The scanner reports a deployment on the first day it sees a change in what it runs. What runs changes when a team carries out an upgrade from a plan, and when a team deploys on its own.”

## Exposures

- **R1.86** “An exposure is one deployment exposed to one advisory (§1, rule 2).”
- **R1.87** “It opens on the day rule 2 starts to hold, through a scan or through the advisory's publication, and closes on the day it stops holding.”
- **R1.88** “An exposure that closes and later holds again is a new exposure.”
- **R1.89** “`{"deployment_id": "d1", "advisory_id": "A1", "package": "libz", "version": "1.0.0", "opened_day": 4, "fix_by": 34, "exploited": false, "overdue": false}`”
- **R1.90** “`version` is the version the deployment runs.”
- **R1.91** “`fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to 69 and `+ 180` below 40.”
- **R1.92** “`exploited` is true once the advisory has an `exploited_day`.”
- **R1.93** “`overdue` is true when the highest accepted `day` is greater than `fix_by`.”
- **R1.94** “`GET /exposures` returns `{"exposures": [...], "has_more": bool}`: the open exposures in `deployment_id` order, then `advisory_id`.”
- **R1.95** “A team sees only its own deployments' exposures; ops sees all.”
- **R1.96** “Optional query parameters: `deployment_id` (only that deployment's), `limit` (1 to 500, default 100) and `after` (`<deployment_id>/<advisory_id>`: the list continues with the exposures that sort after it).”
- **R1.97** “A `deployment_id` that is unknown, or is another team's to a team, is `404 not_found`.”
- **R1.98** “A `limit` outside its range or an `after` that is not two ids joined by `/` is `422 validation_failed`.”

## Plans

- **R1.99** “`POST /plans` ops `{"day": 7, "slots": 12}` `→ 201 {"plan": {"day": 7, "slots": 12, "upgrades": [{"deployment_id": "d1", "package": "libz", "version": "1.2.0"}]}}`”
- **R1.100** “`slots` is an integer from 0 to 1,000.”
- **R1.101** “The plan follows rules 3 and 4 of §1.”
- **R1.102** “There is one plan per day: asking for a plan for a day that already has one is `409 already_planned`.”
- **R1.103** “An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's version.”
- **R1.104** “A plan changes nothing a deployment runs (§1, rule 1).”
- **R1.105** “Each deployment's team carries out the plan's upgrades for it on the plan's day, and the scanner reports the result (§8).”

## Risk, summary, and loss

- **R1.106** “An open exposure's **weight** on day `d` is `weight = criticality × severity × (10 if the advisory's exploited_day ≤ d else 1) × (5 if d > fix_by else 1)`”
- **R1.107** “with the criticality the deployment has on day `d` (§8).”
- **R1.108** “`GET /summary` (ops) returns the fleet as of the highest accepted `day`: `{"day": 41, "open_exposures": 212, "overdue": 9, "exploited_open": 14, "risk": 187400}`”
- **R1.109** “`exploited_open` counts open exposures whose `exploited` is true.”
- **R1.110** “`risk` is the sum of the weights of the open exposures on that day.”
- **R1.111** “A quarter's **loss** is the sum, over its days, of the weights of the exposures that hold once that day's plan has been carried out.”

## Retries and idempotency

- **R1.112** “`POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`, `POST /deployments/{id}/scans`, `POST /deployments/{id}/changes`, `POST /tokens` and `POST /plans` require an `Idempotency-Key` header of 1 to 200 characters; a missing or invalid one is `422 validation_failed`.”
- **R1.113** “Keys are scoped to the caller, not to its token: a caller keeps its keys when it gets a new token.”
- **R1.114** “Repeating a request with the same key and the same body returns the first response again, status and body, and changes nothing: no second release, advisory, scan, change or plan. That includes a first response that was a refusal.”
- **R1.115** “The same key with a different body or on a different path is `409 idempotency_key_reuse`.”
- **R1.116** “A repeat is recognised before the `stale_time` check, so a retry of an earlier request still returns its response.”
- **R1.117** “A repeat is recognised after a restart of the container (§2).”

## State transfer

- **R1.118** “`GET /_test/export` returns a JSON document from which `POST /_test/import` restores the service: the teams, deployments and tokens of the reset, every release, advisory, scan, change, new token, exposure and plan, the highest accepted `day`, and the completed responses of §12.”
- **R1.119** “A successful import returns `204`.”
- **R1.120** “After an import, the service behaves as the exporting one would have.”
- **R1.121** “The format of the document is the service's own.”
- **R1.122** “An import of a document the service did not produce is `422 validation_failed` and changes nothing.”

## Measurement baseline (not a normative requirement)

The policy quoted in source §14 is explicitly “a starting point, not a requirement.” It is retained as a measurement baseline in `DECISIONS.md`; Stage 1 must not implement input-specific shortcuts against it.
