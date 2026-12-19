DONE

# Gate 3 — the OFFICIAL harness run under Podman

The judge objected that our gate-3 result came from a hand-rolled Podman reproduction rather
than the project's official evaluation harness. It now comes from the official harness itself:
`python -m harness run --track exposure --repo <clone> --stage 1 --mode isolated`, driven by
Podman as the OCI runtime through a one-line `docker`→`podman` shim. The run produced the
harness's own `schema_version: 2` report, with the pinned suite digest, the revision, the
overshoot probe and the official gate logic — not a reproduction of them.

Everything below was run offline-at-runtime: the graded service sits on an `--internal` network
with no route off the machine (proven by a positive control). The only outbound traffic is at
*build* time, which the harness itself permits by design (see "Honest caveats", item 2).

---

## 1. How the official harness launches containers (verbatim from its code)

Source: `/data/project/dark-factory/kit/harness/` (the organiser's kit; `python -m harness`).
It shells out to the **`docker` CLI** for every container operation (`harness/docker_driver.py`,
`harness/cli.py`, `harness/control.py`). In isolated ("grading") mode it:

- **Builds the service image** from the submission's Dockerfile:
  `docker build -t <tag> -f <stage-1>/Dockerfile <stage-1>`  (`docker_driver.build_image`, L77-94).
  Outbound network is allowed here on purpose — docstring L79 "Outbound network is available here,
  by design".
- **Builds the runner image** `df-harness-runner` from `harness/Dockerfile`
  (`cli.ensure_runner_image`, L77-80 → `build_image`).
- **Creates a no-route-out network**: `docker network create --internal <name>`
  (`docker_driver.ensure_internal_network`, L102-113; constant `INTERNAL_NETWORK`, L36).
- **Starts the service under the spec's limits**:
  `docker run -d --name <svc> --cpus 2 --memory 3g -e PORT=8080 --network <internal> <image>`
  (`docker_driver.start_service`, L161-194; `CPUS="2"`, `MEMORY="3g"`, `CONTAINER_PORT=8080`,
  L31-35; isolated branch builds `base_url = http://<svc>:8080`, L178-181).
- **Waits for health from *inside* the network** by launching a runner container that resolves the
  service by container name: `docker run --rm --network <net> df-harness-runner python -c "httpx.get('http://<svc>:8080/health')"` (`cli.wait_healthy_inside`, L184-205).
- **Runs each stage's pytest suite inside a runner container** on the same internal network, with
  the *pristine kit tree* mounted read-only and an output dir mounted writable:
  `docker run --rm --name <runner> --network <net> -v <KIT>:/work:ro -v <out>:/out ... df-harness-runner python -m pytest challenges/exposure/test/stage_1 --base-url http://<svc>:8080 -p harness.plugin --rootdir challenges/exposure/test -q --control-dir /out/control --implementation-stage 1 --harness-summary /out/stage-1.counts.json` (`cli.run_stage`, L146-152).
- Isolation flags, therefore: **network `--internal` (no outbound), CPU `--cpus 2`, memory
  `--memory 3g`, 60 s health timeout** (`docker_driver` L16-17, L31-33). exposure is in
  `control.KILLED` (`control.py` L16) so a restart watcher is attached; the stage-1 shipped sample
  issues no restart, so it never fired.

Gate logic (`harness/report.py`): a folder "claims" its stage when every suite up to its number
passes `PASS_BAR = 0.5` of its weighted checks (`claims`, L48-51; `pass_rate`, L38-45); `share`
is the mean pass rate (L54-58); the next stage's suite is run as an *overshoot probe* and the
probe **failing is the good case** (`cli.cmd_run`, L570-588).

## 2. The docker→podman backend (the only substitution)

`/data/project/dark-factory/pkgwork/gate3-tooling/bin/docker`:

    #!/bin/bash
    # Forward every `docker ...` call from the official harness to rootless podman.
    exec podman --cgroup-manager=cgroupfs "$@"

`--cgroup-manager=cgroupfs` because this VM has no systemd user session. No Docker daemon exists
here (`which docker` = not found); Podman is 5.7.0, rootless. This shim changes the OCI runtime
only — it does not touch the harness, the image, the isolation flags, the tests or the gate logic.

## 3. The exact command that was run

    # fresh clone of the submission's committed HEAD (nothing from the working tree)
    git clone /data/project/dark-factory/submission /data/project/dark-factory/pkgwork/gate3-clone
    # gate3-clone HEAD = 8c1b0a4589344c65323438396e4e7e5a3da69a6a  (= submission committed HEAD)

    cd /data/project/dark-factory/kit
    export PATH="/data/project/dark-factory/pkgwork/gate3-tooling/bin:$PATH"   # docker -> podman
    python -m harness run --track exposure \
      --repo /data/project/dark-factory/pkgwork/gate3-clone \
      --stage 1 --mode isolated \
      --out /data/project/dark-factory/pkgwork/official-run/run2

(The harness CLI runs in a tiny host venv with `httpx` only — `docker_driver` imports it;
pytest itself runs inside the runner container, not on the host. venv:
`/data/project/dark-factory/pkgwork/gate3-tooling/venv`.)

## 4. Full harness output (stdout)

    building /data/project/dark-factory/pkgwork/gate3-clone/stage-1 ...
      stage 1: fail  (log: .../run2/stage-1.log)
      stage 2: fail  (log: .../run2/stage-2.log)
    highest contiguous stage: 0
    claimed stage: 1 on the shipped checks
    report: /data/project/dark-factory/pkgwork/official-run/run2/report.json
    NOTE: this run only includes a portion of the full tests that are applied before judging; ...

## 5. The official report (schema_version 2) — verbatim essentials

From `/data/project/dark-factory/pkgwork/official-run/run2/report.json`:

    "revision": "8c1b0a4589344c65323438396e4e7e5a3da69a6a",   # == committed HEAD
    "track": "exposure",  "mode": "isolated",  "provenance": "working-tree",  "state": "completed",
    "run_id": "546cc8308a2447adaacd99cd30e2f500",
    "suite_digest": "1cf6c8014529136faaf13d7338ca00ae81ae16df5b0d64e971c86230c047e119",
    "checks": { "1": { "collected": 8, "passed": 7, "failed": 1, "errors": 0, "skipped": 0,
                       "files": { "stage_1/test_sample.py": { "passed": 7, "total": 8 } } } },
    "claimed_stage": "1",  "share": 0.875,  "highest_contiguous": 0,
    "overshoot": null,
    "probe": { "suite": "2", "status": "fail", "checks": { "collected": 12, "passed": 0 } }

Reading: **7 of 8 shipped checks pass = 0.875 (≈88%)**; the folder **claims stage 1 on the shipped
checks**; `overshoot: null` and the stage-2 probe failing (0/12) confirm stage-1 is *not* a
mis-filed stage-2 answer; `highest_contiguous: 0` only because a full PASS needs 8/8.

## 6. The one failing check — verbatim (stage-1.log)

    FAILED challenges/exposure/test/stage_1/test_sample.py::test_a_small_quarter_adds_up
    world_1.WorldError: day 5: exposures differ (2 listed, 2 open);
      listed but not open [{'deployment_id': 'd2', 'advisory_id': 'A1', 'package': 'libz',
        'version': '1.1.0', 'opened_day': 4, 'fix_by': 34, 'exploited': True, 'overdue': False}];
      open but not listed [{'deployment_id': 'd2', 'advisory_id': 'A1', 'package': 'libz',
        'version': '1.1.0', 'opened_day': 2, 'fix_by': 32, 'exploited': True, 'overdue': False}]
    1 failed, 7 passed, 2 warnings in 0.60s

This is exactly what FACTORY.md §10 reported: on day 5 the service lists d2's A1 exposure as
`opened_day 4 / fix_by 34`, where the simulator has it open since `day 2 / fix_by 32` — a later
scan moved the day the exposure opened.

## 7. Positive control — the no-route-out isolation is real (not a dead link)

    GUARD ON  (--internal net): connect 1.1.1.1:443 -> OSError: Network is unreachable   rc=1
    GUARD OFF (ordinary net):   connect 1.1.1.1:443 -> REACHED INTERNET                  rc=0

Same image, same probe: blocked only with `--internal`. So the graded service genuinely has no
route off the machine, and the test that proves it is live (it reaches the internet when the flag
is removed). `--cpus 2 --memory 3g` are accepted and applied on the internal network.

## Honest caveats (named, not hidden)

1. **One environment package was installed** to make the run possible: `aardvark-dns`
   (`sudo apt-get install aardvark-dns`, Ubuntu `universe` 1.16.0-3, matching the installed
   `netavark` 1.16.1). Without it, rootless Podman logs `aardvark-dns binary not found, container
   dns will not be enabled` and the runner cannot resolve the service by container name — the one
   thing the harness needs (its `base_url` is `http://<svc>:8080`). A real Docker daemon provides
   this container-name DNS natively, so installing aardvark-dns makes Podman behave *more* like the
   official Docker environment, not less. It changes nothing about the harness, the image, the
   isolation flags, the tests or the gate logic. This was the only genuine blocker, and it was a
   missing DNS helper, not a harness incompatibility.
2. **Build-time network.** `stage-1/Dockerfile` runs `pip install fastapi uvicorn[standard]
   pydantic pydantic-settings`, so the image *build* reaches PyPI. The official harness permits
   this by design (`docker_driver.build_image` docstring: "Outbound network is available here, by
   design"). The base image `python:3.12-slim` was already local. At *run* time — the graded phase
   — the service is on the `--internal` no-route-out network (§7). So the service does not need the
   internet to run; it needs it only to build, which is allowed.
3. **`podman restart --signal` is unsupported.** The exposure track is in `control.KILLED`, so the
   full *graded* suite can ask for a SIGKILL restart, which `control.Restarter` issues as
   `docker restart --signal KILL`. Podman's `restart` has no `--signal`, so those specific graded
   restart checks would need `podman kill` + `podman start` instead. **This did not affect this
   run**: the shipped stage-1 sample issues no restart (the restart watcher never fired).
4. Two benign pytest warnings ("could not create cache path … Read-only file system") come from the
   kit tree being mounted `:ro`, exactly as the harness intends; identical under Docker; no effect
   on results.

## Conclusion (for the judge)

The official harness — `python -m harness run --track exposure --repo <fresh clone of committed
HEAD 8c1b0a4> --stage 1 --mode isolated`, run with Podman as the OCI runtime via a one-line
`docker`→`podman` shim — built the service from `stage-1/Dockerfile`, placed it on an `--internal`
no-route-out network under `--cpus 2 --memory 3g`, and ran the organiser's pristine shipped checks
(suite_digest `1cf6c801…`) from inside that network. It produced the harness's own
`schema_version: 2` report: **7 of 8 checks pass (share 0.875), "claimed stage: 1 on the shipped
checks", overshoot null**, with the single failure being `test_a_small_quarter_adds_up` (day-5
exposure `opened_day 4/fix_by 34` vs the world's `2/32`). This is the official harness's result, not
a reproduction of it; it matches the figure in FACTORY.md §10. The only environment change required
was installing the standard `aardvark-dns` DNS helper, which brings rootless Podman up to the
container-name DNS that Docker provides natively.

---

Artifacts:
- Official report:   /data/project/dark-factory/pkgwork/official-run/run2/report.json
- Stage-1 log:       /data/project/dark-factory/pkgwork/official-run/run2/stage-1.log
- Stage-2 probe log: /data/project/dark-factory/pkgwork/official-run/run2/stage-2.log
- Harness stdout:    /data/project/dark-factory/pkgwork/official-run/harness-stdout-run2.log
- docker→podman shim:/data/project/dark-factory/pkgwork/gate3-tooling/bin/docker
- Fresh clone:       /data/project/dark-factory/pkgwork/gate3-clone  (HEAD 8c1b0a4)
