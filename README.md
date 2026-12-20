# Swift Bot Labs: a four-seat dark factory — building the BAND harness's `exposure` track

**Team:** Swift Bot Labs. **Track:** Exposure. **Run submitted:** R3, one room, one dispatch.
**Stage reached:** `stage-1/` builds, serves and claims stage 1 on the shipped checks (7 of 8), but the band never
declared it final: on 2026-12-19 at 06:14:49Z, 31 hours into the run, the model governor that all four seats call
through stopped, and the run ended there. Stages 2 to 4 were not started. [FACTORY.md](FACTORY.md) section 8 has
the timeline and the outage.

Four OpenCode seats on open-weight models (NVIDIA API, free tier) worked in one Band Desktop room. The human typed one
message, the dispatch, at 2026-12-17T23:17:32Z, and nothing after it. Spend: $0.

| Seat | Owns | Harness | Model |
|---|---|---|---|
| Foreman | requirements, board, decisions, review, stage reports | OpenCode | `nim/minimaxai/minimax-m3.1-flash` |
| Tester | tests from the quoted spec, every verdict, build checks | OpenCode | `nim/minimaxai/minimax-m3.1-flash` |
| Builder | the service code | OpenCode | `nim/nvidia/nemotron-3-ultra-550b-a55b` |
| Analyst | anything measurable: score against the starting policy, limits, load, UI | OpenCode | `nim/nvidia/nemotron-3-ultra-550b-a55b` |

When a model was out of quota or failing, the governor answered the call from a fallback model
(`nvidia/nemotron-3.5-super-vl-120b-a12b` answered 2,496 of the Foreman's and Tester's calls). FACTORY.md section 9
has calls and tokens per model and per seat.

## In numbers (R3)

| | |
|---|---|
| Room messages | 31,673, of which 1 human text message (the dispatch) |
| Seat text messages | Foreman 136, Tester 43, Builder 20, Analyst 18 |
| Seat tool calls | Foreman 4,704, Tester 4,516, Builder 4,385, Analyst 945 |
| Commits on `main` | 121: Builder 76, Foreman 24, Tester 15, Analyst 6 |
| Build checks (clean clone, no network) | 161, 159 PASS |
| Model calls | 11,209; 573.3 M input tokens (389.8 M cached), 10.0 M output tokens |
| Delivery time (first to last seat message in the room) | 35 h 31 min including post-outage retry events; 30 h 28 min of seat text messages |
| Spend | $0 |

## The 06:15Z outage, and the fix

At 06:14:49Z on 2026-12-19, 31 hours in, the NIM request governor that every seat calls through died — most likely an
out-of-memory kill during a memory crunch on the shared host. Nothing was watching it, so each seat's next model call
failed with `ECONNREFUSED`, the OpenCode sessions ended, and the run stopped. No human had touched the room since the
dispatch 31 hours earlier.

"Nothing restarts it" is the real weakness, and we have closed the half an operator may close without steering the band.
[`ops/governor_watch.sh`](ops/governor_watch.sh) now checks the governor every 60 s and restarts it within seconds when
it is down; [`logs/governor-watch.txt`](logs/governor-watch.txt) shows it catching and clearing a drop at 12:17Z
(down → back up in five seconds). The other half — re-waking a seat whose OpenCode session has already ended — is by
design **beyond an operator's reach**: BAND's person-check refuses a session re-kick that does not originate inside the
room, which is exactly how it stops a human from steering a run. A fully dark factory would carry that supervisor as a
fifth seat that re-kicks the others; ours did not, so an infra outage with no live supervisor ends the run, and the
honest result is a partial one. We left the run where it stopped rather than hand-restart the seats and taint it.

## How to read this repository

| Path | What it is |
|---|---|
| `FACTORY.md` | the factory: seats, setup for another problem, design choices and their cost, how it catches bad work, the run, costs, what failed |
| `mandates/` | the four mandates the seats ran with, each opening with `Harness:`, `Model:`, `Provider:` and `Effort:` |
| `room.json` | the whole room, downloaded from Band Desktop, unchanged |
| `usage.json` | output of `python -m harness usage`: no Claude Code or Codex sessions, because every seat ran OpenCode; tokens are in FACTORY.md |
| `stage-1/` | the service as the band left it: `Dockerfile`, `RUN.md`, source, the band's own tests and measurements |
| `factory/` | the band's shared records: `SPEC.md` (122 quoted requirements), `BOARD.md`, `DECISIONS.md`, `COVERAGE.md`, `CATCHES.md` |
| `ops/`, `logs/` | **added after the run ended**: `governor_watch.sh`, the watchdog that now keeps the NIM governor up, and its state log |
| branch `r3-orphaned-detached-head` | three band commits that ended up on no branch during the run (FACTORY.md section 11) |

Everything under `stage-1/`, `factory/`, `data/` and `PLAN.md` was written and committed by the seats; the history is
pushed as they made it (`git log --format='%an %aI %s'`). We added only this README, `FACTORY.md`, `mandates/`,
`room.json`, `usage.json`, and — after the run had ended — `ops/governor_watch.sh` and `logs/governor-watch.txt` (the
post-outage watchdog and its log), in commits on top. No seat code or seat commit was changed.

## Run stage 1

`docker` or `podman` — the commands are interchangeable (the stage builds the same OCI image either way):

```sh
cd stage-1
podman build -t exposure-stage1 .      # or: docker build -t exposure-stage1 .
podman run -d -p 8080:8080 -e PORT=8080 --name exposure-stage1 exposure-stage1
curl http://localhost:8080/health      # -> {"status":"ok"}
```

## Checks we ran on this repository

- `python -m harness check . --track exposure` (in the organiser's runner image, no network): `ok — gates 1, 2 and the mandate part of gate 4 pass.`
- Stage 1, the **official harness** (`python -m harness run --track exposure --stage 1 --mode isolated` on a fresh clone
  of committed HEAD `8c1b0a4`, Podman as the OCI runtime via a `docker`→`podman` shim): the harness's own `report.json`
  gives `share` 0.875 (7 of 8), `claimed stage: 1 on the shipped checks`, `overshoot` null. The one failure is
  `test_a_small_quarter_adds_up` (a day-5 exposure's open day differs from the simulator's). Report, logs, shim and the
  full code-cited method are in [`gate3/`](gate3/GATE3-OFFICIAL.md).
- `RUN.md` by hand: `/health` answered `{"status":"ok"}`.
- Secret scan of every file and every commit, `room.json` included: clean.
