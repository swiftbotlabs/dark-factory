# Swift Bot Labs: a four-seat dark factory (Exposure track)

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

## How to read this repository

| Path | What it is |
|---|---|
| `FACTORY.md` | the factory: seats, setup for another problem, design choices and their cost, how it catches bad work, the run, costs, what failed |
| `mandates/` | the four mandates the seats ran with, each opening with `Harness:`, `Model:`, `Provider:` and `Effort:` |
| `room.json` | the whole room, downloaded from Band Desktop, unchanged |
| `usage.json` | output of `python -m harness usage`: no Claude Code or Codex sessions, because every seat ran OpenCode; tokens are in FACTORY.md |
| `stage-1/` | the service as the band left it: `Dockerfile`, `RUN.md`, source, the band's own tests and measurements |
| `factory/` | the band's shared records: `SPEC.md` (122 quoted requirements), `BOARD.md`, `DECISIONS.md`, `COVERAGE.md`, `CATCHES.md` |
| branch `r3-orphaned-detached-head` | three band commits that ended up on no branch during the run (FACTORY.md section 11) |

Everything under `stage-1/`, `factory/`, `data/` and `PLAN.md` was written and committed by the seats; the history is
pushed as they made it (`git log --format='%an %aI %s'`). We added only this README, `FACTORY.md`, `mandates/`,
`room.json` and `usage.json`, in commits on top.

## Run stage 1

```sh
cd stage-1
docker build -t exposure-stage1 .
docker run -d -p 8080:8080 -e PORT=8080 --name exposure-stage1 exposure-stage1
curl http://localhost:8080/health
```

## Checks we ran on this repository

- `python -m harness check . --track exposure` (in the organiser's runner image, no network): `ok — gates 1, 2 and the mandate part of gate 4 pass.`
- Stage 1, isolated (clean clone, network with no route out, 2 vCPU, 3 GiB): suite 1 `7 of 8` passed (88%), suite 2
  probe failed as expected, `claimed stage: 1 on the shipped checks`. The failing shipped check is
  `test_a_small_quarter_adds_up`.
- `RUN.md` by hand: `/health` answered `{"status":"ok"}`.
- Secret scan of every file and every commit, `room.json` included: clean.
