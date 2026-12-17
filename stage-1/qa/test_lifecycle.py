"""Black-box checks for releases, advisories, scans, changes, and tokens."""

from __future__ import annotations

import pytest

from conftest import assert_error


def test_release_lifecycle(reset):
    response = reset.post("/releases", token="feed-token", json={"package": "libz", "version": "1.2.0", "day": 0}, key="release-new")
    assert response.status_code == 201
    assert response.json() == {"release": {"package": "libz", "version": "1.2.0", "day": 0}}

    response = reset.post("/releases", token="feed-token", json={"package": "libz", "version": "1.2.0", "day": 0}, key="release-duplicate")
    assert_error(response, 409, "already_released")


def test_advisory_lifecycle_and_exploit_flag(reset):
    body = {
        "advisory_id": "A1",
        "package": "libz",
        "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
        "severity": 75,
        "likelihood": 120,
        "day": 3,
    }
    response = reset.post("/advisories", token="feed-token", json=body, key="adv-new")
    assert response.status_code == 201
    assert response.json() == {
        "advisory": {
            "advisory_id": "A1",
            "package": "libz",
            "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": 75,
            "likelihood": 120,
            "published_day": 3,
            "exploited_day": None,
        }
    }

    response = reset.post("/advisories", token="feed-token", json=body, key="adv-duplicate")
    assert_error(response, 409, "already_exists")

    response = reset.post("/advisories/A1/exploited", token="feed-token", json={"day": 9}, key="exploit")
    assert response.status_code == 200
    assert response.json()["advisory"]["exploited_day"] == 9

    response = reset.post("/advisories/A1/exploited", token="feed-token", json={"day": 10}, key="exploit-duplicate")
    assert_error(response, 409, "already_exploited")

    response = reset.get("/advisories/A1", token="ops-token")
    assert response.status_code == 200
    assert response.json()["advisory"]["exploited_day"] == 9


def test_scan_replaces_all_packages_and_get_orders_them(reset):
    reset.post("/releases", token="feed-token", json={"package": "a", "version": "1.0.0", "day": 0}, key="rel-a")
    reset.post("/releases", token="feed-token", json={"package": "b", "version": "2.0.0", "day": 0}, key="rel-b")
    response = reset.post(
        "/deployments/d1/scans",
        token="scanner-token",
        json={"day": 4, "packages": [{"package": "b", "version": "2.0.0"}, {"package": "a", "version": "1.0.0"}]},
        key="scan-two",
    )
    assert response.status_code == 200
    assert response.json()["deployment"]["packages"] == [
        {"package": "a", "version": "1.0.0"},
        {"package": "b", "version": "2.0.0"},
    ]
    response = reset.post("/deployments/d1/scans", token="scanner-token", json={"day": 5, "packages": []}, key="scan-empty")
    assert response.status_code == 200
    assert response.json()["deployment"]["packages"] == []
    assert response.json()["deployment"]["last_scan_day"] == 5


def test_deployment_read_isolation_and_initial_scan_day(reset):
    response = reset.get("/deployments/d1", token="team-t1")
    assert response.status_code == 200
    assert response.json()["deployment"]["last_scan_day"] is None
    response = reset.get("/deployments/d1", token="team-t2")
    assert_error(response, 404, "not_found")
    response = reset.get("/deployments/d1", token="ops-token")
    assert response.status_code == 200


def test_change_takes_effect_from_its_day(reset):
    response = reset.post("/deployments/d1/changes", token="ops-token", json={"day": 20, "criticality": 5, "windows": [1, 4]}, key="change")
    assert response.status_code == 200
    assert response.json()["deployment"]["criticality"] == 5
    assert response.json()["deployment"]["windows"] == [1, 4]
    response = reset.get("/deployments/d1", token="ops-token")
    assert response.json()["deployment"]["criticality"] == 5


def test_new_token_replaces_caller_token_and_never_echoes_it(reset):
    response = reset.post("/tokens", token="ops-token", json={"role": "feed", "token": "feed-new", "day": 12}, key="new-feed-token")
    assert response.status_code == 200
    assert response.json() == {"token": {"role": "feed", "day": 12}}
    assert "feed-new" not in response.text

    response = reset.get("/deployments/d1", token="feed-token")
    assert_error(response, 401, "unauthenticated")
    response = reset.post("/releases", token="feed-new", json={"package": "libz", "version": "1.0.0", "day": 12}, key="new-token-works")
    assert response.status_code == 201

    response = reset.post("/tokens", token="ops-token", json={"role": "feed", "token": "feed-new", "day": 13}, key="taken-token")
    assert_error(response, 409, "token_taken")
    response = reset.post("/tokens", token="ops-token", json={"team_id": "missing", "token": "x", "day": 13}, key="unknown-team")
    assert_error(response, 404, "not_found")


def test_token_rotation_preserves_caller_idempotency_keys(reset):
    body = {"role": "feed", "token": "feed-rotated", "day": 1}
    first = reset.post("/tokens", token="ops-token", json=body, key="rotate")
    assert first.status_code == 200
    response = reset.post("/releases", token="feed-new", json={"package": "libz", "version": "1.0.0", "day": 1}, key="caller-key")
    assert response.status_code == 201
    response = reset.post("/tokens", token="ops-token", json={"role": "feed", "token": "feed-rotated", "day": 1}, key="rotate")
    assert response.status_code == 200
    response = reset.post("/releases", token="feed-rotated", json={"package": "libz", "version": "1.0.0", "day": 1}, key="caller-key")
    assert response.status_code == 201
    assert response.json() == {"release": {"package": "libz", "version": "1.0.0", "day": 1}}
