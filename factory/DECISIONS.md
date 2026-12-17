# Decisions

## D1. Stage 1 token-body spelling

- **Stage:** 1
- **Decision:** For `POST /tokens`, accept exactly one selector from `role` (values `feed` or `scanner`) or `team_id`; reject bodies naming neither, both, an unknown role, or any extra field with `422 validation_failed`.
- **Reason:** The source sentence “The body names exactly one of `role`, `feed` or `scanner`, and `team_id`” contains a likely enumeration typo (`feed`/`scanner` are role values, not alternate body fields). This interpretation is used consistently by the supplied simulator, which sends `{"role": "feed"|"scanner"}` or `{"team_id": ...}`.

## D1. Stage 1 plan selection baseline

- **Stage:** 1
- **Decision:** Use the source §14 policy as the initial deterministic selection baseline: rank eligible open exposures by weight, then deployment id, then advisory id; choose the oldest released newer version outside every range of that advisory; never duplicate a deployment/package pair.
- **Reason:** Source §14 explicitly says the policy “satisfies this document” and is “a starting point, not a requirement.” It therefore supplies a conforming implementation baseline while leaving room for later-stage measurable improvements.

## D1. Stage 1 exposure storage

- **Stage:** 1
- **Decision:** Store each open exposure's opened day and immutable fix-by day explicitly; compute open/closed transitions when scans or advisories change the facts that determine exposure.
- **Reason:** The source requires exact opening/closing days, reopening as a new exposure, and a fix-by day that never changes. Explicit identity/state makes restart and import behavior deterministic.

## D1. Stage 1 reset-day baseline

- **Stage:** 1
- **Decision:** Treat the highest accepted day after reset as day 0. A subsequent mutation at day 0 is accepted; a negative day is invalid.
- **Reason:** The source says “After a reset the highest accepted `day` is 0” while also requiring every mutation day to be an integer 0 or more. Day 0 is therefore the only consistent baseline.
