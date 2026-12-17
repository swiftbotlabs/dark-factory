"""Black-box checks for exposure transitions, plans, risk arithmetic, and isolation."""

from __future__ import annotations

import pytest

from conftest import assert_error


def publish(reset, package="libz", version="1.0.0", day=0, key="rel"):
    response = reset.post("/releases", token="feed-token", json={"package": package, "version": version, "day": day}, key=key)
    assert response.status_code == 201, response.text
    return response


def advise(reset, advisory_id="A1", package="libz", severity=75, day=3, key="adv"):
    response = reset.post(
        "/advisories",
        token="feed-token",
        json={
            "advisory_id": advisory_id,
            "package": package,
            "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
            "severity": severity,
            "likelihood": 120,
            "day": day,
        },
        key=key,
    )
    assert response.status_code == 201, response.text
    return response


def scan(reset, deployment_id="d1", package="libz", version="1.0.0", day=4, key="scan"):
    response = reset.post(
        f"/deployments/{deployment_id}/scans",
        token="scanner-token",
        json={"day": day, "packages": [{"package": package, "version": version}]},
        key=key,
    )
    assert response.status_code == 200, response.text
    return response


def test_exposure_opens_closes_reopens_with_immutable_fix_by(reset):
    publish(reset, day=0)
    advise(reset, severity=90, day=3)
    scan(reset, day=4)

    response = reset.get("/exposures", token="ops-token")
    assert response.status_code == 200
    exposure = response.json()["exposures"][0]
    assert exposure == {
        "deployment_id": "d1",
        "advisory_id": "A1",
        "package": "libz",
        "version": "1.0.0",
        "opened_day": 4,
        "fix_by": 11,
        "exploited": False,
        "overdue": False,
    }

    scan(reset, version="1.2.0", day=5, key="scan-close")
    assert reset.get("/exposures", token="ops-token").json()["exposures"] == []

    scan(reset, version="1.0.0", day=6, key="scan-reopen")
    reopened = reset.get("/exposures", token="ops-token").json()["exposures"][0]
    assert reopened["opened_day"] == 6
    assert reopened["fix_by"] == 13


def test_fix_by_thresholds_and_advisory_publication_opening(reset):
    publish(reset, day=0)
    scan(reset, day=1)
    for index, (severity, offset) in enumerate(((39, 180), (40, 90), (69, 90), (70, 30), (89, 30), (90, 7), (100, 7)), start=1):
        advisory_id = f"A{index}"
        advise(reset, advisory_id=advisory_id, severity=severity, day=2, key=f"adv-{index}")
    exposures = reset.get("/exposures", token="ops-token").json()["exposures"]
    actual = {item["advisory_id"]: item["fix_by"] - item["opened_day"] for item in exposures}
    assert actual == {"A1": 180, "A2": 90, "A3": 90, "A4": 30, "A5": 30, "A6": 7, "A7": 7}
    assert all(item["opened_day"] == 2 for item in exposures)


def test_change_does_not_move_open_fix_by_and_changes_weight(reset):
    publish(reset, day=0)
    advise(reset, severity=90, day=3)
    scan(reset, day=4)
    assert reset.get("/exposures", token="ops-token").json()["exposures"][0]["fix_by"] == 11

    response = reset.post("/deployments/d1/changes", token="ops-token", json={"day": 5, "criticality": 5, "windows": [1, 4]}, key="criticality")
    assert response.status_code == 200
    exposure = reset.get("/exposures", token="ops-token").json()["exposures"][0]
    assert exposure["fix_by"] == 11

    response = reset.get("/summary", token="ops-token")
    assert response.json()["risk"] == 5 * 90


def test_exposure_team_isolation_and_ordering(reset):
    publish(reset, day=0)
    scan(reset, "d1", day=1)
    scan(reset, "d2", day=1, key="scan-d2")
    for advisory_id in ("B", "A"):
        advise(reset, advisory_id=advisory_id, day=2, key=f"adv-{advisory_id}")

    own = reset.get("/exposures", token="team-t1")
    assert own.status_code == 200
    assert [item["deployment_id"] for item in own.json()["exposures"]] == ["d1", "d1"]
    assert [item["advisory_id"] for item in own.json()["exposures"]] == ["A", "B"]

    other = reset.get("/exposures", token="team-t2")
    assert [item["deployment_id"] for item in other.json()["exposures"]] == ["d2", "d2"]
    all_exposures = reset.get("/exposures", token="ops-token").json()["exposures"]
    assert [(x["deployment_id"], x["advisory_id"]) for x in all_exposures] == [("d1", "A"), ("d1", "B"), ("d2", "A"), ("d2", "B")]


def test_exposure_query_validation_filter_and_paging(reset):
    response = reset.get("/exposures", token="team-t1", params={"deployment_id": "d2"})
    assert_error(response, 404, "not_found")
    response = reset.get("/exposures", token="ops-token", params={"deployment_id": "missing"})
    assert_error(response, 404, "not_found")
    response = reset.get("/exposures", token="ops-token", params={"limit": 0})
    assert_error(response, 422, "validation_failed")
    response = reset.get("/exposures", token="ops-token", params={"limit": 501})
    assert_error(response, 422, "validation_failed")
    response = reset.get("/exposures", token="ops-token", params={"after": "not-two-ids"})
    assert_error(response, 422, "validation_failed")


def test_plan_obeys_window_release_slot_and_pair_limits(reset):
    publish(reset, "libz", "1.0.0", 0, "rel-1")
    publish(reset, "libz", "1.2.0", 0, "rel-2")
    publish(reset, "libz", "2.0.0", 0, "rel-3")
    advise(reset, "A1", "libz", 75, 1, "adv-1")
    advise(reset, "A2", "libz", 80, 1, "adv-2")
    scan(reset, "d1", "libz", "1.0.0", 2, "scan-d1")
    scan(reset, "d2", "libz", "1.0.0", 2, "scan-d2")

    response = reset.post("/plans", token="ops-token", json={"day": 7, "slots": 1}, key="plan-one")
    assert response.status_code == 201
    upgrades = response.json()["plan"]["upgrades"]
    assert len(upgrades) == 1
    assert upgrades[0]["deployment_id"] in {"d1", "d2"}
    assert upgrades[0]["package"] == "libz"
    assert upgrades[0]["version"] == "1.2.0"

    response = reset.get("/deployments/d1", token="ops-token")
    assert all(item["version"] == "1.0.0" for item in response.json()["deployment"]["packages"])

    response = reset.post("/plans", token="ops-token", json={"day": 7, "slots": 2}, key="plan-duplicate")
    assert_error(response, 409, "already_planned")


def test_plan_makes_fewer_than_slots_only_if_no_further_upgrade_closes(reset):
    publish(reset, "libz", "1.0.0", 0, "rel-old")
    publish(reset, "libz", "1.1.0", 0, "rel-inside")
    advise(reset, "A1", "libz", 75, 1, "adv-only")
    scan(reset, "d1", "libz", "1.0.0", 2, "scan-only")
    response = reset.post("/plans", token="ops-token", json={"day": 7, "slots": 5}, key="plan-not-closed")
    assert response.status_code == 201
    assert response.json()["plan"]["upgrades"] == []


def test_plan_pair_duplicate_limit(reset):
    publish(reset, "libz", "1.0.0", 0, "rel-old")
    publish(reset, "libz", "1.2.0", 0, "rel-new")
    advise(reset, "A1", "libz", 90, 1, "adv-a")
    advise(reset, "A2", "libz", 80, 1, "adv-b")
    scan(reset, "d1", "libz", "1.0.0", 2, "scan-pair")
    response = reset.post("/plans", token="ops-token", json={"day": 7, "slots": 3}, key="plan-pair")
    assert response.status_code == 201
    upgrades = response.json()["plan"]["upgrades"]
    assert len(upgrades) == 1
    assert upgrades[0]["deployment_id"] == "d1"
    assert upgrades[0]["package"] == "libz"


def test_summary_exact_risk_and_exploited_arithmetic(reset):
    publish(reset, day=0)
    advise(reset, "A1", severity=90, day=3)
    scan(reset, day=4)
    response = reset.get("/summary", token="ops-token")
    assert response.json() == {"day": 4, "open_exposures": 1, "overdue": 0, "exploited_open": 0, "risk": 270}

    response = reset.post("/advisories/A1/exploited", token="feed-token", json={"day": 5}, key="exploit")
    assert response.status_code == 200
    response = reset.get("/summary", token="ops-token")
    assert response.json() == {"day": 5, "open_exposures": 1, "overdue": 0, "exploited_open": 1, "risk": 2700}

    response = reset.post("/deployments/d1/changes", token="ops-token", json={"day": 12, "criticality": 5}, key="overdue")
    assert response.status_code == 200
    response = reset.get("/summary", token="ops-token")
    assert response.json() == {"day": 12, "open_exposures": 1, "overdue": 1, "exploited_open": 1, "risk": 13500}
