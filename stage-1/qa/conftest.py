"""Shared black-box fixtures for the Stage 1 HTTP contract tests."""

from __future__ import annotations

import os
import uuid
from typing import Any

import pytest
import requests


BASE_URL = os.environ.get("EXPOSURE_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
TIMEOUT = float(os.environ.get("EXPOSURE_REQUEST_TIMEOUT", "10"))


class Client:
    """Small HTTP client that deliberately exposes no product internals."""

    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url
        self.session = requests.Session()

    def request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        json: Any = None,
        key: str | None = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> requests.Response:
        request_headers = dict(headers or {})
        if token is not None:
            request_headers["Authorization"] = f"Bearer {token}"
        if key is not None:
            request_headers["Idempotency-Key"] = key
        return self.session.request(
            method,
            f"{self.base_url}{path}",
            json=json,
            params=params,
            headers=request_headers,
            timeout=TIMEOUT,
        )

    def get(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("POST", path, **kwargs)


@pytest.fixture(scope="session")
def client() -> Client:
    return Client()


@pytest.fixture()
def reset(client: Client) -> Client:
    body = {
        "teams": [
            {"team_id": "t1", "token": "team-t1"},
            {"team_id": "t2", "token": "team-t2"},
        ],
        "deployments": [
            {
                "deployment_id": "d1",
                "team_id": "t1",
                "criticality": 3,
                "windows": [0, 3],
            },
            {
                "deployment_id": "d2",
                "team_id": "t2",
                "criticality": 2,
                "windows": [1, 4],
            },
        ],
        "feed_token": "feed-token",
        "scanner_token": "scanner-token",
        "ops_token": "ops-token",
    }
    response = client.post("/_test/reset", json=body)
    assert response.status_code == 204, response.text
    return client


@pytest.fixture()
def unique_key() -> str:
    return f"qa-{uuid.uuid4()}"


def assert_error(response: requests.Response, status: int, code: str) -> None:
    """Assert the exact public error envelope required by R1.37."""
    assert response.status_code == status, response.text
    assert set(response.json()) == {"error"}
    assert set(response.json()["error"]) == {"code", "message"}
    assert response.json()["error"]["code"] == code
    assert isinstance(response.json()["error"]["message"], str)
    assert response.json()["error"]["message"]
