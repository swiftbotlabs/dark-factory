# FACTORY.md

How our factory is built, how to stand it up for another problem, what it cost, how it catches bad work, and what
went wrong in the run we submit. Each section names the files its numbers come from, so a reader can recompute them.

## 1. The factory in one paragraph

Four seats in one Band Desktop room, each an OpenCode agent on an open-weight model from the NVIDIA API free tier.
The human types one dispatch and nothing else. The Foreman turns a stage's material into numbered requirements that
quote their source sentence, splits the work into items and sends each item to its owner and to the Tester at the
same time. The Builder and the Analyst write product code, the Tester writes tests from the quoted requirements and
gives every verdict, and the Foreman reviews and decides. The repository is the band's memory (`factory/SPEC.md`,
`BOARD.md`, `DECISIONS.md`, `COVERAGE.md`, `CATCHES.md`); the room is its only channel. Three small tools give the seats a
clean-copy build check, a stage opener and the shipped sample checks. A request governor between OpenCode and the
model API keeps long agent loops on track: it queues for the rate limit, falls back to another model when one is down,
and refuses a short list of commands that broke earlier rehearsals.

## 2. Seats

| Seat (handle) | Mandate | Harness | Model in the mandate | Owns | Never does |
|---|---|---|---|---|---|
| Foreman (`df-foreman`) | `mandates/foreman.md` | OpenCode 1.19.6 | `nim/minimaxai/minimax-m3.1-flash` | requirements, board, decisions, review, opening stages, reports to the human | product code, tests |
| Tester (`df-tester`) | `mandates/tester.md` | OpenCode 1.19.6 | `nim/minimaxai/minimax-m3.1-flash` | tests from the quoted requirements, coverage, every verdict, build checks, crash-restart and concurrency checks, `CATCHES.md` | product code |
| Builder (`df-builder`) | `mandates/builder.md` | OpenCode 1.19.6 | `nim/nvidia/nemotron-3-ultra-550b-a55b` | core service code; copies each stage folder forward | tests |
| Analyst (`df-analyst`) | `mandates/analyst.md` | OpenCode 1.19.6 | `nim/nvidia/nemotron-3-ultra-550b-a55b` | anything measurable: the score against the starting policy, limits, load, the user interface | tuning to one seed |

Effort: OpenCode's default for every seat (no reasoning-effort setting was changed).

Fallback model: when a model is out of quota or keeps failing, the governor serves the call from the next model in a
fixed chain (section 7). In the submitted run this mattered: 2,496 of the Foreman's and Tester's calls were answered
by `nvidia/nemotron-3.5-super-vl-120b-a12b` (section 9).

Why these models. On 2026-12-14 we gave seven open models on the NVIDIA API the same 6.5k-token spec and one "write
the module" tool call. Nemotron 3 Ultra wrote correct, concise code fastest (16 s), so it writes code. MiniMax M3.1
Flash was correct and answered short turns in about a second, so it plans, tests and reviews. A different model
family checks than builds, so review is not the builder grading itself. step-5-preview passed the short test, but in
a rehearsal at about 60k tokens of context it started writing tool calls as plain text and re-read the same lines 15
times in 14 minutes; we dropped it. Kimi K3.1, GLM 5.3 Flash and Mistral Large 4 were overloaded or took 155 to 250 s
per call on the free tier.

Why four seats and not three: the Exposure track has a scored objective (loss against a starting policy). A seat that
owns "what can be measured" (the Analyst) keeps the objective from being an afterthought of the Builder's queue. The
cost is coordination: the Foreman sent 17 handoffs to the Analyst and 105 to the Builder in the submitted run.

## 3. Standing it up for another problem

Nothing in `mandates/` names a track, an endpoint, a field or an error code. To point the factory at a different job:

1. **Band Desktop** (we used 0.6.3) with four agents created as OpenCode seats, workspace `/work/result`. Each seat's
   Band instructions point at its file in `mandates/`. Each file opens with `Harness:`, `Model:`, `Provider:` and
   `Effort:`. The OpenCode config gives every seat one agent prompt (`seat`), quoted at the end of each mandate.
   OpenCode settings that matter: `compaction.auto: false` (a compacted session lost its mandate in a rehearsal),
   `snapshot: false`, tools `task`, `todowrite`, `webfetch` and `skill` off.
2. **Model provider**: OpenCode provider `nim` with base URL `http://127.0.0.1:8895/v1`, which is the governor. The
   governor forwards to `https://integrate.api.nvidia.com`. The API key stays in the OpenCode config; the governor
   only passes the request header through and never stores it.
3. **Three seat tools** on the seats' path in `/work/bin/`. They are thin clients; the work happens in a check service
   on the host, outside the seats' sandbox, one request at a time:
   - `factory-check N`: clones the committed HEAD of the result repository, builds `stage-N/` from its Dockerfile,
     starts it on a container network with no route out (2 vCPU, 3 GiB) and waits for `/health`. It prints
     `build check: PASS` or the build or service log lines (stdout and stderr) that explain the failure. If the check
     service is down it says `CHECK ERROR ... infrastructure fault, not a verdict` and exits 3, so a seat retries
     instead of concluding the folder is broken.
   - `open-stage N`: copies stage N's material (spec, shipped sample checks, simulator) into `/work/kit/`, and only
     when the previous folder passes the build check. Later material is not visible to the seats before that.
   - `sample-checks N <url>`: runs the shipped sample checks of suites 1..N against a service a seat started.
4. **An empty git repository** at `/work/result` with two hooks:
   - `pre-commit` (`seat-identity`): finds the committing seat from the process tree and refuses a commit authored
     under another seat's name, refuses product files in stage folders from the Tester or the Foreman, and refuses
     virtual environments, bytecode and caches.
   - `reference-transaction`: a branch may only move forward. Reset to an older commit, amend, rebase and branch
     deletion are refused, because history is the evidence of who did what.
5. **Between runs**: a hold file makes the governor end every turn at once, the seats are stopped, and everything a
   seat could read from earlier runs (old result trees, kits, checks, governor logs, and OpenCode's session store,
   which is the seats' memory of past conversations) is moved out of the sandbox. The submitted run started with an
   empty session store (archive taken 2026-12-17 22:34Z).
6. **Dispatch**: one message to the Foreman in a fresh room with all four seats added. Ours is quoted in section 8.
   It names the track, the result repository, the three tools and the working rules, and nothing about design.

Before every run a mandate gate checks `mandates/` against the organiser's vocabulary list and every spec's paths and
headings, with a positive control (a mandate that contains a spec must fail). `python -m harness check` on this
repository also passes the mandate rule (section 10).

## 4. The protocol (the same 13 rules in every mandate)

The rules that carried the most weight:
- **Handoffs carry the whole task**: the item, the full quoted text of every requirement, what changed, the revision,
  the command and its last output lines. A seat writes the message to a file and posts it with Band's send command;
  long ones go out as numbered parts.
- **Owner and Tester start together** from the quoted requirements. Tests never come from the shipped checks, which
  are a 3% sample at stage 1. Code shaped to a check, or importing the simulator, is a defect.
- **Evidence over opinion**: done means a command passed. The receiver checks that the named revision exists and
  reruns the command before acting on a handoff.
- **One verdict per revision**, act on the newest message only, no status posts, no acknowledgements.
- **History is evidence**: commit as yourself, small, with the item id; never amend, rebase or force-push.
- **Stages are sealed**: a stage's material opens only when the previous folder is final, and a folder never changes
  after the next stage opens.

## 5. Design choices and what they cost

| Choice | Why | Cost we measured |
|---|---|---|
| One shared working tree for four seats | every seat sees every commit at once and nobody merges; the build check clones from it | seats committed each other's uncommitted edits (section 11) and one checkout orphaned three commits |
| Requirements numbered and quoted in `factory/SPEC.md` | handoffs can quote exact text instead of "see R4"; review compares code to the sentence | the Foreman's first pass at stage 1 took 8 minutes and produced 122 requirements (`R1.1` to `R1.122`) |
| Tester writes its own suite from the spec | the shipped checks are a 3% sample; the graded suite covers every sentence | the Tester made 4,516 tool calls, about as many as the Builder |
| Free open-weight models behind a governor | $0 spend | the free tier allows about 40 requests per minute across all seats; 2,786 calls waited for a retry after a rate-limit or overload answer |
| Build check in a clean clone, no network | a service that only runs from the working tree, or needs the internet, fails when judged | 161 build checks in the run, each a full container build |
| No human input after the dispatch | the run must be a dark-factory run | when the model service died, nothing in the room could restart it (section 8) |

## 6. How the factory catches a bad result

Five layers, each with an example from the submitted run (room `8c19e602-...`, repository history):

1. **Build check service** (`factory-check`). 161 checks ran in the submitted run, 159 passed (`checks/` answers of
   the check service). The first two, at 23:41:21Z and 23:41:51Z on revision `30ee5b5`, failed with
   `Error loading ASGI app. Could not import module "app.main"`: the Analyst's first commit had picked up a
   `Dockerfile` and two `app/` modules from the shared tree, but no `app/main.py`. The Builder's skeleton `bead42f`, with
   `app/main.py`, landed at 23:42:16Z and the check passed at 23:42:20Z.
2. **The Tester's own suite**, written from the quoted requirements. Example: at 01:33:25Z on 2026-12-19 the Tester
   failed Builder revision `9deeac8` (`1 failed, 43 passed`, R1.35: scanned packages must come back sorted by name;
   it also found R1.77, an unreleased version accepted with 200 instead of `409`). The Builder committed `fae2024` at
   01:37:15Z; the Tester passed it at 01:40:31Z (`44 passed`).
3. **Tester review of another builder's module**. Catch C9 (commit `cc3bdb5`, 2026-12-18 09:17Z): the Analyst's upgrade
   planner compared candidate releases with the version stored on the exposure instead of the version the deployment
   runs, so it could "upgrade" a deployment to an older version (R1.6), and its fix-by days ignored the severity bands
   (R1.91). Evidence in the catch: `3 failed, 6 passed`. The Analyst fixed it (`35a3a6c` 15:15Z and later commits) and
   the Tester passed it at 22:49Z and again on `562e8bc` at 01:50Z. Caveat: this planner lives in
   `stage-1/policy/`, and the shipped service (`stage-1/Dockerfile` copies only `app/`) has its own planner in
   `app/main.py`, so this catch improved the Analyst's measurement baseline, not the service.
4. **Foreman review of the diff**. At 01:58:40Z the Foreman reviewed the Tester-passed revision `fae2024` against the
   requirements and reopened the work as item S1-B2 with nine defects (`factory/CATCHES.md` C3), among them a token
   request with no selector answered 200 instead of `422`, a path checked before permission, unsorted packages, a
   pagination edge, summary arithmetic and idempotency key reuse. The Builder's next eight commits (`1f26b31` at
   02:13Z to `9a1b0a6` at 06:12Z) each name the requirement they fix (R1.41, R1.57, R1.108, R1.115).
5. **The governor's checks** (section 7) caught process failures rather than wrong code: 5 messages that named a
   commit id that does not exist, 1,120 handoffs sent while the seat's edits were still uncommitted, 725 loops on the
   same command, 35 commands that would have discarded another seat's uncommitted work, 30 `pkill`/`killall` calls,
   13 duplicate room messages, and one attempt to post as the human account. Each was refused or answered with a
   correction note (counts from the governor log, window of the run).

What the factory did not catch is in section 11.

## 7. The request governor

OpenCode talks to the governor on `127.0.0.1:8895` inside the sandbox; the governor talks to the NVIDIA API. Settings
in the submitted run: 8,192 output tokens per call, 240 s upstream timeout, 5-minute timeout on every shell command.

- **Context**: when a request's estimated input is over 60,000 tokens, the governor first replaces old tool outputs
  with a stub (the call stays listed, so the seat knows what it ran and can run it again), then drops the oldest whole
  turns after the system prompt, and clips any single tool result over 12,000 characters to its head and tail. A file
  read that a later edit made out of date is also replaced by a stub. In the submitted run 10,650 of 11,393 requests
  were trimmed.
- **Rate and failure**: on a 429, 500 or 503 answer it waits (the provider's retry-after, at most 90 s) and retries, so
  seats queue instead of failing. A model that is out of daily quota, or keeps answering 503, is set aside (the window
  doubles from 10 minutes up to an hour), and its calls go to the next model in the chain:
  `minimax-m3.1-flash -> nemotron-3.5-super-vl-120b-a12b -> nemotron-3-ultra-550b-a55b -> minimax-m3.1-flash`
  (and `step-5-preview -> minimax-m3.1-flash`).
- **Turn shape**: after 60 model steps a seat is told to finish (commit, one handoff, end); a turn ends at 200 steps. A
  Builder or Analyst turn that has changed no file by step 25 is told to make its change or end. A turn that tries to end
  without a handoff is asked to post one. A "no reply" call ends the turn.
- **Room hygiene**: Band posts a seat's plain text into the room, so the governor blanks narration beside tool calls and
  the final text after a handoff. It refuses an identical room message from the same seat and the room's task board
  (`factory/BOARD.md` is the board), repairs a send command that put its `--body-file` flag inside the quoted message text, quotes the heredoc a room message is written with so its code spans survive the shell, and removes a few
  sections of Band's runtime guidance that a factory seat does not use (people-facing plan, diagram and question
  flows, generic room etiquette).
- **Safety of the shared tree**: refuses commands that discard uncommitted changes, `pkill` and `killall`, and every
  command that acts as the human account. Backgrounded server starts are wrapped so they do not hold the shell tool open.
- **Truth checks after each send**: every commit-like id in the message is looked up with `git cat-file`; files the seat
  edited in that turn but did not commit are listed back to it.
- **Mandate restore**: if a session no longer carries the seat's mandate, it is put back.

The exact texts the governor can inject into a seat's context, verbatim:

```text
[factory runtime] This turn has run {n} model steps. Finish now: commit what passes, post one handoff with the room's send command (or none if nothing changed), then end the turn.
[factory runtime] This turn has run {n} model steps and changed no file. If an item handed to you asks for a change, stop reading now: edit the files for its first failing requirement, run that test, commit, and hand it on; read again only to check a specific line. If nothing asks you for a change, end the turn without posting.
[factory runtime] You are ending your turn without posting a handoff in the room. If your item is not finished, keep working now (call tools) until its command passes and it is committed. Then post the handoff with the room's send command (protocol rule 4), then end the turn.
[factory runtime] You have run the same command {n} times in a row with no new result. Stop repeating it. Read your inbox with the room's inbox command and act on any new message; if nothing needs you, end your turn without posting (a new message will wake you).
[factory runtime] The message you just posted names {revs}, which is not a commit in the repository (the current HEAD is {head}). Never type a commit id from memory: copy it from `git rev-parse HEAD` or `git log`. Post one short correction to the same people with the real commit id.
[factory runtime] Your message went out, but these files, which you changed in this turn, are not committed: {files}. The revision you named does not contain that change. Commit them now (as yourself, by path), run the item's check on the commit, then post one short message to the same people with the new commit id.
factory: the room task board is not used in this factory. factory/BOARD.md in the repository is the board. Post a handoff with the room's send command only when you have a revision, a verdict or a decision; otherwise end your turn.
NOT RUN: this command acts as the human account, which no seat may use. Post as your seat: band --profile default --session <your session> send <room id> --body-file /tmp/<file> (the @handles on the file's first line).
NOT RUN: this command discards uncommitted changes in the shared working tree, which can be another seat's work in progress. To undo your own edit, write the file back with the edit tool. To test a clean revision, run /work/bin/factory-check (it builds a clean copy) or use `git worktree add --detach /tmp/<name> <rev>`.
NOT RUN: pkill/killall stop every matching process, including other seats' services and this tool's own shell. Stop the process you started by its pid: start it with `... & echo $! > /tmp/<name>.pid` and stop it with `kill $(cat /tmp/<name>.pid)`; to find a lost one, `pgrep -af <pattern>` and kill that pid.
Continue now: call exactly one tool, or if your step is finished, give your final reply (at most 120 words, no thinking out loud).
```

None of them names the track, the spec or a design. They are the same for any job.

## 8. The submitted run (R3)

- Room: `8c19e602-28c3-4d2c-ba13-1aba32b0a897`, created by the human account (Swift Bot Labs). The four seats were
  added at 2026-12-17T23:15:05Z; the dispatch was typed at **23:17:32Z**. The room holds 31,673 messages and exactly
  one human text message, the dispatch (`room.json`).
- The dispatch, verbatim after the `@Foreman` mention:

  > New job for the factory. Build the service of the track named below in four stages, one complete, buildable service folder per stage, coordinating every seat in this room. Track: exposure. Result repository: /work/result (empty git repository, branch main). Commit only there. Tools: /work/bin/open-stage N opens stage N's material (spec under /work/kit/stage-N/, shipped sample checks and any simulator under /work/kit/test/); it refuses until the previous folder passes the build check. /work/bin/factory-check N is the build check: a clean copy of the committed revision, built from stage-N/Dockerfile and started with no network. /work/bin/sample-checks N <url> runs the shipped sample checks against a service you start. Open stage N+1 only when stage-N/ is final: committed, reviewed, build check passing. Do not open later material early. Layout: stage-1/ to stage-4/ in the result repository, each with its own Dockerfile, RUN.md and source. Start each stage by copying the previous folder (without any .git directory) and extending the copy; never change a folder after the next stage is opened. Build to the specification. The shipped checks are a small sample of the graded tests; the graded tests cover the whole specification. Every handoff carries the complete requirements it asks for. Run one check at a time. After each stage, post the stage outcome to me (stage, revision, check output, known gaps), then continue with the next stage without waiting. Nobody asks me anything; resolve questions inside the band and record the decision. Finish with one final report.

### Timeline of stage 1 (UTC)

| When | What (source) |
|---|---|
| 12-17 23:17:32 | dispatch (room) |
| 23:25:38 | Foreman commits `factory/SPEC.md` (122 quoted requirements) and the board, `0651abf` |
| 23:33:01 | Analyst's first commit (starting policy and measurement harness), `30ee5b5` |
| 23:42:16 | Builder's service skeleton, `bead42f`; build check PASS at 23:42:20 |
| 12-18 01:57:21 | first Tester PASS (Analyst item S1-A1) |
| 12-18 04:04 to 12-19 05:54 | 20 Tester messages carry a FAIL verdict and 7 a PASS verdict (room) |
| 12-19 01:40:31 | Tester PASS on the Builder's item at `fae2024` (`44 passed`) |
| 01:58:40 | Foreman review reopens the Builder's work as S1-B2 (section 6) |
| 05:54:58 | last verdict: Tester FAIL on the service, `11 failed, 84 passed` on its suite (room) |
| 06:12:10 | last commit: Builder `9a1b0a6`, idempotency key reuse (R1.115) |
| **06:14:49** | **last model call; the governor processes are gone** (governor log) |

### The outage, plainly

At 06:14:49Z on 2026-12-19 the three governor processes in the sandbox stopped. That is the time of the last logged
model call. One minute earlier, at 06:13:49Z, the machine had 6% of its memory available and no free swap, and the
host's out-of-memory guard was terminating other jobs (system journal). No log line names the governor as killed, so
the cause is likely but not proven. Nothing in the factory restarted the governor: we had a watchdog for the check
service, but not for the governor.

- 06:15:59 to 06:16:04: Builder, Foreman and Tester each posted `Internal error: Cannot connect to API: ECONNREFUSED`
  (the only 3 error messages in the room).
- After that, Band kept starting turns about once a minute and each ended without a model call: the Foreman until
  06:39:56, the Builder and the Tester until 08:20:21.
- 10:47:08 to 10:48:27: the three seats' runtimes re-initialised (Band `task ready` events). No turn followed. These are
  the last seat messages in the room.
- 12:15: we restarted the governor and added a watchdog (`df-governor-watch`: checks every 60 s, restarts it, logs
  every state change; proven by killing the governor at 12:17:02, back at 12:17:07).

We did not resume the run. The dispatch named all four stages, so any new message in the room would be human input,
and a new dispatch would be a rerun. **Stage 1 was never declared final by the band, no stage report was posted, and
stages 2 to 4 were not started.** `stage-1/` is the band's last committed state, unedited.

### Delivery time

Measured from `room.json` (first and last message with an Agent sender):
- 35 h 31 min, from 12-17 23:17:35 to 12-19 10:48:27, if the automatic post-outage events count;
- 30 h 28 min of seat text messages, from the Foreman's first handoff at 12-17 23:26:41 to the Tester's last verdict at
  12-19 05:54:58;
- the work itself (dispatch to last commit) took 30 h 55 min.

## 9. Measured cost and time

**Spend: $0.** Every model call went to the NVIDIA API free tier. No paid key, no local model. Hardware: one
virtual machine with 12 vCPUs and 23 GiB of memory, shared with other jobs; Band Desktop, the four seats and the
governor ran in one rootless container on it, and the build checks ran in containers beside it.

`usage.json` lists no models: it is the output of `python -m harness usage /work/result` over the seats' machine, and
that command reads only Claude Code and Codex session logs, which an OpenCode seat does not write (0 sessions). The
tokens below come from the governor's log (`sbx-home/ops/llm-nim.jsonl` on our machine), which records the
provider's own `usage` for every call. Window: dispatch to the outage (12-17 23:17:31Z to 12-19 06:15:00Z), 11,393
log lines, 11,209 answered calls.

Per model (the model that actually answered):

| Model | Calls | Input tokens | of which cached | Output tokens | Served as fallback |
|---|---:|---:|---:|---:|---|
| `minimaxai/minimax-m3.1-flash` | 3,777 | 191,516,302 | 120,034,012 | 2,609,160 | 262 calls for nemotron-3-ultra |
| `nvidia/nemotron-3-ultra-550b-a55b` | 4,936 | 239,318,287 | 182,479,616 | 2,734,542 | 17 calls for minimax |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | 2,496 | 142,462,282 | 87,292,352 | 4,661,599 | all 2,496 for minimax |
| **Total** | **11,209** | **573,296,871** | **389,805,980** | **10,005,301** | |

Per seat:

| Seat | Calls | Input tokens | Output tokens | Models that answered |
|---|---:|---:|---:|---|
| Foreman | 3,172 | 164,987,772 | 3,402,977 | minimax 1,905, nemotron-3.5-super 1,261, nemotron-3-ultra 6 |
| Tester | 2,859 | 157,087,427 | 3,611,582 | minimax 1,615, nemotron-3.5-super 1,235, nemotron-3-ultra 9 |
| Builder | 4,285 | 218,932,768 | 2,569,946 | nemotron-3-ultra 4,100, minimax 185 |
| Analyst | 893 | 32,288,904 | 420,796 | nemotron-3-ultra 821, minimax 72 |

Upstream errors in the window: 40 rate-limit answers (429, retried) and 2 bad gateways (502). The governor's
interventions in the same window: 3,947 finish-now notes, 1,265 blanked narrations, 1,120 uncommitted-edit notes,
725 loop notes, 499 no-change notes, 311 wrapped background starts, 35 refused discards, 31 task-board refusals, 30
refused `pkill`/`killall`, 13 refused duplicate messages, 5 wrong-commit-id notes, 1 refused human-account command.

Room activity (`room.json`): seat text messages Foreman 136, Tester 43, Builder 20, Analyst 18; tool calls Foreman
4,704, Tester 4,516, Builder 4,385, Analyst 945. Handoffs by `@handle` (sender to receiver): Foreman to Tester 113,
Foreman to Builder 105, Foreman to Analyst 17, Tester to Foreman 41, Tester to Builder 33, Tester to Analyst 12,
Builder to Foreman 20, Builder to Tester 20, Analyst to Tester 18, Analyst to Foreman 17, Analyst to Builder 4. Every
pair of seats except Builder and Analyst exchanged messages in both directions.

Commits on `main` (121): Builder 76, Foreman 24, Tester 15, Analyst 6 (seat names normalised; some commits use the
seat's handle as author name).

## 10. What we checked on this repository

- `python -m harness check . --track exposure` (the organiser's harness, run in its own container image with no
  network): see the README for the output line.
- Gate 3 — the **official harness** (`python -m harness run --track exposure --stage 1 --mode isolated`) on a fresh
  clone of committed HEAD `8c1b0a4`, run with Podman as the OCI runtime through a one-line `docker`→`podman` shim (this
  VM has no Docker daemon). The harness built `stage-1/` from its Dockerfile, placed the service on an `--internal`
  no-route-out network under `--cpus 2 --memory 3g`, and ran the organiser's pristine shipped checks
  (`suite_digest 1cf6c801…`) from inside that network. It produced the harness's own `schema_version: 2` report:
  `share` **0.875** (7 of 8), `claimed_stage` **1** ("claimed stage: 1 on the shipped checks"), `overshoot` null. The
  single failure is `test_a_small_quarter_adds_up`: on day 5 the service reports an exposure opened day 4 (fix-by day
  34) where the simulator has it open since day 2 (fix-by day 32) — a later scan moved the day the exposure opened. A
  quarter that fails this audit scores 0, so we expect a low Exposure score for stage 1. The report, logs, the shim and
  the full code-cited method are in `gate3/` ([gate3/GATE3-OFFICIAL.md](gate3/GATE3-OFFICIAL.md)). Honest caveats, stated
  there: one standard DNS helper (`aardvark-dns`) was installed so rootless Podman resolves the service by container
  name, which Docker provides natively; the image *build* reaches PyPI (the harness permits this) while the graded *run*
  is isolated (positive control: `--internal` → network unreachable); and one graded-suite SIGKILL-restart feature would
  need `podman kill`+`start` under Podman, though the stage-1 shipped sample never triggers it.
- `stage-1/RUN.md` followed by hand (build, run, `curl /health`): `{"status":"ok"}` within 1 s.
- A secret scan of every file and every blob in the history, `room.json` included, by value against every credential
  we hold and by shape: clean. The only e-mail addresses are the seats' `@band.local` commit identities and two
  package authors' addresses that appear in `pip show` output inside `room.json`.

## 11. What failed, and what we changed

**R1** (2026-12-16 06:07Z, room `f9549915-...`): aborted after 5 h with stage 1 not final. All four build checks failed
on `/health`, and our check service's summary hid the reason, so the band could not see why. The sandbox's Band daemon
also hung for about 26 minutes. Changed: the check summary now leads with the result line, shows what `/health`
answered, and adds the service log tail.

**R2** (2026-12-16 11:11Z, room `b51329a3-...`): stopped after 13 h with stage 1 not final. The check service had died
with the session that started it; three check requests went unanswered and the Foreman concluded that no build check
was possible and stopped. The one check that ran printed an empty reason: the service's traceback went to stderr,
which the check did not read. Rerun after R2 on the band's last revision, it showed `ModuleNotFoundError: No module
named 'uvicorn'`, a one-line Dockerfile fix the band never saw. Changed: the check
returns stdout, stderr and the exit code; the check service runs as a supervised system unit with a heartbeat; `factory-check` reports
`CHECK ERROR ... not a verdict` when the service is down, so seats retry; mandates rule 9 says a missing answer is an
infrastructure fault and a failing build check goes to the folder's author with its log lines.

**R3** (submitted): the band worked 31 hours on stage 1 without a stage verdict. What went wrong:
- **Infrastructure**: the model governor died at 06:14:49Z (section 8) and nothing restarted it. Changed after the run:
  a watchdog unit for the governor. Not changed in the submitted run.
- **Slow convergence on the service**: 20 Tester messages carried a FAIL verdict. Several were about the order in
  which a request's checks apply (token, permission, path, body, idempotency, staleness: R1.41), which the Builder
  fixed one endpoint at a time.
- **Three commits lost from `main`**. At 04:27:19Z a seat checked out revision `6d08648` in the shared working tree
  (detached HEAD) to test it. The Tester then committed a regression test and a catch record (`7c945a3`, `2f390dd`)
  and the Analyst committed the R1.6 fix for its planner (`4b8e8bd`, 05:07:42Z) on that detached HEAD. At 05:20:37Z a
  seat checked out `main` again, which left the three commits on no branch. At 05:45 the Foreman closed the Analyst's
  item citing the Tester's earlier PASS on `562e8bc`, although the Tester had failed it on R1.6 at 05:06. Our hooks guard branches, so they did not see this. We pushed the three commits unchanged as the
  branch `r3-orphaned-detached-head` so the history the seats made is complete; `main` does not contain them. Fix for
  the next run: refuse commits on a detached HEAD in the pre-commit hook, and test old revisions only in a separate
  worktree (the governor's refusal note already suggests `git worktree add`; nothing enforced it).
- **Ownership leaks in the shared tree**: 6 Builder commits touched test folders (`qa/`, `tester/`, `tests/`) and 4
  touched the Analyst's `policy/` or `measurements/`; the Analyst's first commit picked up service files; the Tester committed another seat's
  uncommitted product edit once (`874eb56`) and a data fixture once (`57de933`). The pre-commit hook enforces ownership only when it can identify the seat from the process tree. Fix:
  per-seat worktrees for writing, one shared tree for reading.
- **The Analyst's planner is not in the service**: `stage-1/Dockerfile` copies only `app/`, so `stage-1/policy/` and
  `stage-1/measurements/` are measurement tools, not shipped behaviour.

## 12. Files

| Path | What it is |
|---|---|
| `mandates/` | the four seat mandates the run used, byte for byte, each followed by the OpenCode agent prompt every seat also had |
| `room.json` | the whole room, downloaded from Band Desktop (room menu, Download, Full transcript), unchanged |
| `usage.json` | output of `python -m harness usage` (0 Claude Code or Codex sessions: all seats ran OpenCode) |
| `stage-1/` | the service as the band left it at `9a1b0a6`: `Dockerfile`, `RUN.md`, `app/`, the band's own tests (`tester/`, `qa/`, `tests/`), the Analyst's planner and measurement harness |
| `factory/` | the band's shared records: `SPEC.md`, `BOARD.md`, `DECISIONS.md`, `COVERAGE.md`, `CATCHES.md` |
| `PLAN.md`, `data/` | committed by the band during the run |
| branch `r3-orphaned-detached-head` | the three band commits that ended up on no branch (section 11) |
