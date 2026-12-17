"""Black-box checks for validation, authorization, check order, and day handling."""

from __future__ import annotations

import pytest

from conftest import assert_error


def test_health_and_public_error_envelope(reset):
    response = reset.get("/health")
    assert response.status_code == 200

    response = reset.get("/deployments/d1")
    assert_error(response, 401, "unauthenticated")


@pytest.mark.parametrize(
    "path,method,body,token,key",
    [
        ("/releases", "POST", {"package": "libz", "version": "1.2.0", "day": 0}, "feed-token", "k"),
        ("/advisories", "POST", {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], "severity": 75, "likelihood": 120, "day": 3}, "feed-token", "k"),
        ("/advisories/A1/exploited", "POST", {"day": 9}, "feed-token", "k"),
        ("/deployments/d1/scans", "POST", {"day": 4, "packages": []}, "scanner-token", "k"),
        ("/deployments/d1/changes", "POST", {"day": 20, "criticality": 5}, "ops-token", "k"),
        ("/tokens", "POST", {"role": "feed", "token": "new-feed", "day": 12}, "ops-token", "k"),
        ("/plans", "POST", {"day": 7, "slots": 12}, "ops-token", "k"),
    ],
)
def test_mutation_requires_idempotency_key(reset, path, method, body, token, key):
    response = reset.request(method, path, token=token, json=body)
    assert_error(response, 422, "validation_failed")


@pytest.mark.parametrize(
    "path,method,body,token,status,code",
    [
        ("/releases", "POST", {"package": "libz", "version": "1.2.0", "day": 0}, "team-t1", 403, "forbidden"),
        ("/advisories", "POST", {"advisory_id": "A1", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], "severity": 75, "likelihood": 120, "day": 3}, "team-t1", 403, "forbidden"),
        ("/deployments/d1/scans", "POST", {"day": 4, "packages": []}, "ops-token", 403, "forbidden"),
        ("/deployments/d1/changes", "POST", {"day": 20, "criticality": 5}, "feed-token", 403, "forbidden"),
        ("/tokens", "POST", {"role": "feed", "token": "new-feed", "day": 12}, "feed-token", 403, "forbidden"),
        ("/plans", "POST", {"day": 7, "slots": 12}, "scanner-token", 403, "forbidden"),
    ],
)
def test_role_isolation(reset, path, method, body, token, status, code):
    response = reset.request(method, path, token=token, json=body, key="role-check")
    assert_error(response, status, code)


def test_known_but_forbidden_and_unknown_id_order(reset):
    response = reset.post("/deployments/missing/scans", token="ops-token", json={"day": 0, "packages": []}, key="order")
    assert_error(response, 403, "forbidden")

    response = reset.post("/deployments/missing/scans", token="scanner-token", json={"bad": "body"}, key="order")
    assert_error(response, 404, "not_found")

    response = reset.post("/deployments/missing/scans", token="scanner-token", json={"bad": "body"}, key="order")
    assert_error(response, 422, "validation_failed")


def test_token_precedes_body_and_permission_precedes_path(reset):
    response = reset.post("/deployments/missing/scans", token="bogus", json={"bad": "body"}, key="missing")
    assert_error(response, 401, "unauthenticated")

    response = reset.post("/deployments/missing/scans", token="feed-token", json={"bad": "body"}, key="missing")
    assert_error(response, 403, "forbidden")


@pytest.mark.parametrize(
    "body",
    [
        {"package": "libz", "version": "1.2.0", "day": 0, "extra": True},
        {"package": "Libz", "version": "1.2.0", "day": 0},
        {"package": "libz", "version": "01.2.0", "day": 0},
        {"package": "libz", "version": "1.2", "day": 0},
        {"package": "libz", "version": "1.2.0", "day": -1},
        {"package": "libz", "version": "1.2.0", "day": 1.5},
        {"package": "libz", "version": "1.2.0"},
    ],
)
def test_release_validation_and_allowlist(reset, body):
    response = reset.post("/releases", token="feed-token", json=body, key="bad-release")
    assert_error(response, 422, "validation_failed")


def test_advisory_range_and_numeric_validation(reset):
    invalid_bodies = [
        {"advisory_id": "A", "package": "libz", "ranges": [], "severity": 75, "likelihood": 120, "day": 3},
        {"advisory_id": "A", "package": "libz", "ranges": [{"introduced": "2.0.0", "fixed": "1.0.0"}], "severity": 75, "likelihood": 120, "day": 3},
        {"advisory_id": "A", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.0.0"}], "severity": 75, "likelihood": 120, "day": 3},
        {"advisory_id": "A", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.0.0", "extra": 1}], "severity": 75, "likelihood": 120, "day": 3},
        {"advisory_id": "A", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.0.0"}], "severity": 101, "likelihood": 120, "day": 3},
        {"advisory_id": "A", "package": "libz", "ranges": [{"introduced": "1.0.0", "fixed": "1.0.0"}], "severity": 75, "likelihood": 1001, "day": 3},
    ]
    for body in invalid_bodies:
        response = reset.post("/advisories", token="feed-token", json=body, key="bad-advisory")
        assert_error(response, 422, "validation_failed")


def test_scan_validation_and_unknown_release(reset):
    reset.post("/releases", token="feed-token", json={"package": "libz", "version": "1.0.0", "day": 0}, key="scan-release")
    bad = [
        {"day": 1, "packages": [{"package": "libz", "version": "1.0.0", "extra": 1}]},
        {"day": 1, "packages": [{"package": "libz", "version": "1.0.0"}, {"package": "libz", "version": "1.0.0"}]},
        {"day": 1},
        {"day": 1, "packages": {}},
    ]
    for body in bad:
        response = reset.post("/deployments/d1/scans", token="scanner-token", json=body, key="bad-scan")
        assert_error(response, 422, "validation_failed")
    response = reset.post("/deployments/d1/scans", token="scanner-token", json={"day": 1, "packages": [{"package": "missing", "version": "1.0.0"}]}, key="unknown-release")
    assert_error(response, 409, "unknown_release")


def test_change_validation(reset):
    bad = [
        {"day": 2, "criticality": 0},
        {"day": 2, "criticality": 6},
        {"day": 2, "windows": []},
        {"day": 2, "windows": [0, 0]},
        {"day": 2, "windows": [7]},
        {"day": 2},
        {"day": 2, "criticality": 3, "extra": True},
    ]
    for body in bad:
        response = reset.post("/deployments/d1/changes", token="ops-token", json=body, key="bad-change")
        assert_error(response, 422, "validation_failed")


def test_plan_slots_validation(reset):
    for slots in [-1, 1001, 1.5, "3", True]:
        response = reset.post("/plans", token="ops-token", json={"day": 7, "slots": slots}, key="bad-plan")
        assert_error(response, 422, "validation_failed")


def test_token_body_exactly_one_selector(reset):
    invalid = [
        {"token": "x", "day": 1},
        {"role": "feed", "team_id": "t1", "token": "x", "day": 1},
        {"role": "ops", "token": "x", "day": 1},
        {"role": "feed", "token": "x", "day": 1, "extra": True},
        {"feed": True, "token": "x", "day": 1},
    ]
    for body in invalid:
        response = reset.post("/tokens", token="ops-token", json=body, key="bad-token")
        assert_error(response, 422, "validation_failed")


def test_stale_day_precedes_state_check_and_changes_nothing(reset):
    response = reset.post("/releases", token="feed-token", json={"package": "libz", "version": "1.0.0", "day": 10}, key="stale")
    assert response.status_code == 201
    response = reset.post("/releases", token="feed-token", json={"package": "other", "version": "1.0.0", "day": 9}, key="stale-state")
    assert_error(response, 409, "stale_time")
    response = reset.post("/releases", token="feed-token", json={"package": "other", "version": "1.0.0", "day": 10}, key="stale-state")
    assert response.status_code == 201


def test_reset_validation_is_atomic(reset):
    before = reset.get("/_test/export").json()
    bad = {
        "teams": [{"team_id": "t1", "token": "x"}],
        "deployments": [{"deployment_id": "d1", "team_id": "missing", "criticality": 3, "windows": [0]}],
        "feed_token": "f",
        "scanner_token": "s",
        "ops_token": "o",
    }
    response = reset.post("/_test/reset", json=bad)
    assert_error(response, 422, "validation_failed")
    assert reset.get("/_test/export").json() == before
