"""Tester-owned fixtures for the Stage 1 black-box checks.

These tests talk to a running service over its public HTTP interface only.
No product module is imported; nothing here is copied from the shipped
sample checks.
"""

import os

import pytest
import requests

BASE_URL = os.environ.get("EXPOSURE_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
TIMEOUT = 10

RESET_BODY = {
    "teams": [
        {"team_id": "t1", "token": "team-token-t1"},
        {"team_id": "t2", "token": "team-token-t2"},
    ],
    "deployments": [
        {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
        {"deployment_id": "d2", "team_id": "t2", "criticality": 2, "windows": [0, 3]},
    ],
    "feed_token": "feed-token",
    "scanner_token": "scanner-token",
    "ops_token": "ops-token",
}


_KEY_INDEX = {}


def _unique_key(key):
    """Give each distinct key in this run a stable per-run suffix.

    A reset must not let one test's key collide with another's; the same key
    string always maps to the same header value within a run, so replay
    semantics stay observable.
    """

    if key not in _KEY_INDEX:
        _KEY_INDEX[key] = len(_KEY_INDEX) + 1
    return "%s-r%d" % (key, _KEY_INDEX[key])


class Api:
    """Small HTTP helper: every request carries an explicit token and key."""

    def __init__(self, base_url):
        self.base_url = base_url

    def request(self, method, path, token=None, json=None, key=None, params=None):
        headers = {}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        if key is not None:
            headers["Idempotency-Key"] = _unique_key(key)
        # No connection pooling: a server that closes a connection must not
        # poison the next request in the same test.
        return requests.request(
            method, self.base_url + path, headers=headers, json=json,
            params=params, timeout=TIMEOUT,
        )

    def get(self, path, token=None, params=None):
        return self.request("GET", path, token=token, params=params)

    def post(self, path, token=None, json=None, key=None, params=None):
        return self.request("POST", path, token=token, json=json, key=key, params=params)


@pytest.fixture(scope="session")
def api():
    return Api(BASE_URL)


@pytest.fixture()
def reset(api):
    """Replace all service state with the documented reset body."""

    response = api.post("/_test/reset", json=RESET_BODY)
    assert response.status_code == 204, response.text
    return api


@pytest.fixture()
def seeded(reset):
    """Reset plus the releases and advisories used by the exposure checks."""

    reset.post("/releases", token="feed-token", key="seed-rel-100",
               json={"package": "libz", "version": "1.0.0", "day": 0})
    reset.post("/releases", token="feed-token", key="seed-rel-120",
               json={"package": "libz", "version": "1.2.0", "day": 0})
    reset.post("/advisories", token="feed-token", key="seed-adv-a1",
               json={"advisory_id": "A1", "package": "libz",
                     "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                     "severity": 75, "likelihood": 120, "day": 1})
    return reset
