"""Black-box checks for idempotency, export/import, concurrency, and durability."""

from __future__ import annotations

import concurrent.futures
import os
import signal
import subprocess
import time
from pathlib import Path

import pytest
import requests

from conftest import assert_error


def test_idempotency_replays_success_and_refusal(reset, unique_key):
    body = {"package": "libz", "version": "1.0.0", "day": 0}
    first = reset.post("/releases", token="feed-token", json=body, key=unique_key)
    assert first.status_code == 201
    second = reset.post("/releases", token="feed-token", json=body, key=unique_key)
    assert second.status_code == first.status_code
    assert second.json() == first.json()

    refused = reset.post("/releases", token="feed-token", json=body, key=unique_key + "-refused")
    assert refused.status_code == 409
    replay = reset.post("/releases", token="feed-token", json=body, key=unique_key + "-refused")
    assert replay.status_code == 409
    assert replay.json() == refused.json()


def test_idempotency_key_reuse_and_caller_scope(reset):
    key = "scope-key"
    body = {"package": "libz", "version": "1.0.0", "day": 0}
    first = reset.post("/releases", token="feed-token", json=body, key=key)
    assert first.status_code == 201
    changed = reset.post("/releases", token="feed-token", json={**body, "version": "1.1.0"}, key=key)
    assert_error(changed, 409, "idempotency_key_reuse")
    other_path = reset.post("/advisories", token="feed-token", json={"advisory_id": "A", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "2.0.0"}], "severity": 1, "likelihood": 1, "day": 0}, key=key)
    assert_error(other_path, 409, "idempotency_key_reuse")


def test_idempotency_is_before_stale_check(reset):
    key = "stale-replay"
    body = {"package": "libz", "version": "1.0.0", "day": 5}
    first = reset.post("/releases", token="feed-token", json=body, key=key)
    assert first.status_code == 201
    reset.post("/releases", token="feed-token", json={"package": "other", "version": "1.0.0", "day": 10}, key="advance")
    replay = reset.post("/releases", token="feed-token", json=body, key=key)
    assert replay.status_code == first.status_code
    assert replay.json() == first.json()


def test_concurrent_identical_requests_have_one_serial_result(reset):
    body = {"package": "libz", "version": "1.0.0", "day": 0}
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        responses = list(pool.map(lambda _: reset.post("/releases", token="feed-token", json=body, key="concurrent-identical"), range(10)))
    assert {response.status_code for response in responses} == {201}
    assert len({response.text for response in responses}) == 1


def test_concurrent_conflicting_requests_equal_a_serial_order(reset):
    body = {"package": "libz", "version": "1.0.0", "day": 0}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        first_future = pool.submit(reset.post, "/releases", token="feed-token", json=body, key="conflict-a")
        second_future = pool.submit(reset.post, "/releases", token="feed-token", json=body, key="conflict-b")
        responses = [first_future.result(), second_future.result()]
    assert sorted(response.status_code for response in responses) == [201, 409]


def test_export_import_round_trip(reset):
    reset.post("/releases", token="feed-token", json={"package": "libz", "version": "1.0.0", "day": 0}, key="export-release")
    reset.post("/advisories", token="feed-token", json={"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], "severity": 75, "likelihood": 120, "day": 1}, key="export-advisory")
    reset.post("/deployments/d1/scans", token="scanner-token", json={"day": 2, "packages": [{"package": "libz", "version": "1.0.0"}]}, key="export-scan")
    reset.post("/deployments/d1/changes", token="ops-token", json={"day": 3, "criticality": 5, "windows": [1, 4]}, key="export-change")
    reset.post("/plans", token="ops-token", json={"day": 4, "slots": 2}, key="export-plan")
    exported = reset.get("/_test/export")
    assert exported.status_code == 200
    document = exported.json()

    response = reset.post("/_test/import", json=document)
    assert response.status_code == 204
    assert reset.get("/_test/export").json() == document
    assert reset.get("/summary", token="ops-token").json()["open_exposures"] == 1

    replay = reset.post("/releases", token="feed-token", json={"package": "libz", "version": "1.0.0", "day": 0}, key="export-release")
    assert replay.status_code == 201


def test_import_rejects_foreign_document_atomically(reset):
    before = reset.get("/_test/export").json()
    response = reset.post("/_test/import", json={"made": "up"})
    assert_error(response, 422, "validation_failed")
    assert reset.get("/_test/export").json() == before
