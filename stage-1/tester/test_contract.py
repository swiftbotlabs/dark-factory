"""Black-box checks for the runtime contract: errors, validation, allowlists,
check order, roles and team isolation, and tokens.

Requirements exercised (factory/SPEC.md): R1.36-R1.61, R1.62-R1.85, R1.94-R1.98.
"""

import pytest

from conftest import RESET_BODY


def envelope(response):
    body = response.json()
    assert set(body) == {"error"}, body
    assert set(body["error"]) == {"code", "message"}, body
    return body["error"]["code"]


# --- R1.36 / R1.37 ---------------------------------------------------


def test_health_is_200_and_public(reset):
    response = reset.get("/health")
    assert response.status_code == 200
    assert "error" not in response.json()


def test_error_envelope_shape(reset):
    response = reset.get("/deployments/d1", token="nope")
    assert response.status_code == 401
    assert envelope(response) == "unauthenticated"
    assert isinstance(response.json()["error"]["message"], str)


# --- R1.38 / R1.39: malformed bodies, ranges and field allowlists ----


@pytest.mark.parametrize("body", [
    {},                                            # missing field
    {"package": "libz", "version": "1.0.0"},        # missing day
    {"package": "libz", "version": "1.0.0", "day": "x"},   # wrong type
    {"package": "libz", "version": "1.0.0", "day": -1},   # out of range
    {"package": "libz", "version": "1.0", "day": 0},      # bad version
    {"package": "libz", "version": "01.0.0", "day": 0},   # leading zero
    {"package": "libz", "version": "1.0.0", "day": 0, "extra": 1},  # unknown field
])
def test_release_body_validation_and_allowlist(reset, body):
    response = reset.post("/releases", token="feed-token", key="k-rel-bad", json=body)
    assert response.status_code == 422, response.text
    assert envelope(response) == "validation_failed"


def test_advisory_ranges_and_numbers(reset):
    # ranges must hold 1..10 entries
    for count in (0, 11):
        ranges = [{"introduced": "1.0.0", "fixed": "1.1.0"}] * count
        body = {"advisory_id": "A%d" % count, "package": "libz", "ranges": ranges,
                "severity": 10, "likelihood": 10, "day": 0}
        response = reset.post("/advisories", token="feed-token", key="k-adv-%d" % count, json=body)
        assert response.status_code == 422, response.text
        assert envelope(response) == "validation_failed"

    # severity 0..100 and likelihood 0..1000
    for severity, likelihood in ((-1, 0), (101, 0), (0, -1), (0, 1001)):
        body = {"advisory_id": "An", "package": "libz",
                "ranges": [{"introduced": None, "fixed": None}],
                "severity": severity, "likelihood": likelihood, "day": 0}
        response = reset.post("/advisories", token="feed-token", key="k-adv-n", json=body)
        assert response.status_code == 422, response.text
        assert envelope(response) == "validation_failed"


def test_nested_object_unknown_field_is_rejected(reset):
    body = {"advisory_id": "A1", "package": "libz",
            "ranges": [{"introduced": "1.0.0", "fixed": "1.1.0", "nope": True}],
            "severity": 10, "likelihood": 10, "day": 0}
    response = reset.post("/advisories", token="feed-token", key="k-adv-extra", json=body)
    assert response.status_code == 422, response.text
    assert envelope(response) == "validation_failed"


def test_windows_and_criticality_ranges(reset):
    body = dict(RESET_BODY)
    body["deployments"] = [{"deployment_id": "d1", "team_id": "t1",
                            "criticality": 9, "windows": [0]}]
    response = reset.post("/_test/reset", json=body)
    assert response.status_code == 422, response.text
    assert envelope(response) == "validation_failed"

    body["deployments"] = [{"deployment_id": "d1", "team_id": "t1",
                            "criticality": 3, "windows": []}]
    response = reset.post("/_test/reset", json=body)
    assert response.status_code == 422, response.text

    body["deployments"] = [{"deployment_id": "d1", "team_id": "t1",
                            "criticality": 3, "windows": [1, 1]}]
    response = reset.post("/_test/reset", json=body)
    assert response.status_code == 422, response.text

    body["deployments"] = [{"deployment_id": "d1", "team_id": "t1",
                            "criticality": 3, "windows": [7]}]
    response = reset.post("/_test/reset", json=body)
    assert response.status_code == 422, response.text


def test_reset_rejects_unknown_team_and_bad_ids(reset):
    body = dict(RESET_BODY)
    body["deployments"] = [{"deployment_id": "d1", "team_id": "nope",
                            "criticality": 3, "windows": [0]}]
    response = reset.post("/_test/reset", json=body)
    assert response.status_code == 422, response.text

    body = dict(RESET_BODY)
    body["deployments"] = [{"deployment_id": "bad id!", "team_id": "t1",
                            "criticality": 3, "windows": [0]}]
    response = reset.post("/_test/reset", json=body)
    assert response.status_code == 422, response.text


# --- R1.40: unknown path id -----------------------------------------


def test_unknown_path_id_is_404(reset):
    response = reset.get("/deployments/nosuch", token="ops-token")
    assert response.status_code == 404
    assert envelope(response) == "not_found"

    response = reset.get("/advisories/nosuch", token="ops-token")
    assert response.status_code == 404
    assert envelope(response) == "not_found"


# --- R1.41: exact check order ---------------------------------------


def test_token_precedes_permission_path_and_body(reset):
    # no token + wrong role + unknown path id + malformed body -> 401
    response = reset.post("/deployments/nosuch/scans",
                          json={"garbage": True})
    assert response.status_code == 401
    assert envelope(response) == "unauthenticated"

    # wrong role + unknown path id + malformed body -> 403
    response = reset.post("/deployments/nosuch/scans", token="feed-token",
                          json={"garbage": True}, key="k1")
    assert response.status_code == 403
    assert envelope(response) == "forbidden"

    # right role + unknown path id + malformed body -> 404
    response = reset.post("/deployments/nosuch/scans", token="scanner-token",
                          json={"garbage": True}, key="k2")
    assert response.status_code == 404
    assert envelope(response) == "not_found"


def test_path_id_precedes_body(reset):
    response = reset.post("/deployments/nosuch/scans", token="scanner-token",
                          json={"garbage": True}, key="k3")
    assert response.status_code == 404
    assert envelope(response) == "not_found"


def test_body_precedes_repeated_key(reset):
    reset.post("/releases", token="feed-token", key="order-key",
               json={"package": "libz", "version": "1.0.0", "day": 0})
    # same key, malformed body -> body failure (422), not the replay
    response = reset.post("/releases", token="feed-token", key="order-key",
                          json={"garbage": True})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"


def test_repeated_key_precedes_stale_time(reset):
    first = reset.post("/releases", token="feed-token", key="stale-order",
                       json={"package": "libz", "version": "1.0.0", "day": 0})
    assert first.status_code == 201
    # a later accepted day raises the highest day
    reset.post("/releases", token="feed-token", key="stale-order-2",
               json={"package": "libz", "version": "1.1.0", "day": 5})
    # retry of the first request: replay wins over stale_time
    replay = reset.post("/releases", token="feed-token", key="stale-order",
                        json={"package": "libz", "version": "1.0.0", "day": 0})
    assert replay.status_code == 201
    assert replay.json() == first.json()


def test_stale_time_precedes_state_check(reset):
    reset.post("/releases", token="feed-token", key="stale-state-1",
               json={"package": "libz", "version": "1.0.0", "day": 5})
    # unknown deployment AND stale day -> path ids are checked before stale_time
    response = reset.post("/deployments/nosuch/scans", token="scanner-token",
                          key="stale-state-2",
                          json={"day": 0, "packages": []})
    assert response.status_code == 404  # path ids are checked before stale_time

    # known state, stale day -> 409 stale_time and nothing changes
    response = reset.post("/releases", token="feed-token", key="stale-state-3",
                          json={"package": "libz", "version": "1.0.0", "day": 0})
    assert response.status_code == 409
    assert envelope(response) == "stale_time"
    # day 5 is not stale, so the state check runs: libz 1.0.0 is already released
    response = reset.post("/releases", token="feed-token", key="stale-state-4",
                          json={"package": "libz", "version": "1.0.0", "day": 5})
    assert response.status_code == 409
    assert envelope(response) == "already_released"


# --- R1.42 / R1.47: reset replaces state, invalid reset changes nothing


def test_reset_replaces_all_state_and_invalid_reset_changes_nothing(reset):
    reset.post("/releases", token="feed-token", key="r-1",
               json={"package": "libz", "version": "1.0.0", "day": 3})
    response = reset.post("/_test/reset", json={"teams": [], "nope": 1})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"
    # the earlier release is still there
    response = reset.post("/releases", token="feed-token", key="r-2",
                          json={"package": "libz", "version": "1.0.0", "day": 3})
    assert response.status_code == 409
    assert envelope(response) == "already_released"


def test_reset_clears_releases_advisories_and_plans(reset):
    reset.post("/releases", token="feed-token", key="r3",
               json={"package": "libz", "version": "1.0.0", "day": 0})
    response = reset.post("/_test/reset", json=RESET_BODY)
    assert response.status_code == 204
    response = reset.post("/releases", token="feed-token", key="r4",
                          json={"package": "libz", "version": "1.0.0", "day": 0})
    assert response.status_code == 201


# --- R1.48 / R1.49 / R1.50: authentication and roles ----------------


def test_missing_and_unknown_tokens_are_401(reset):
    response = reset.get("/deployments/d1")
    assert response.status_code == 401
    assert envelope(response) == "unauthenticated"

    response = reset.get("/deployments/d1", token="who-knows")
    assert response.status_code == 401
    assert envelope(response) == "unauthenticated"


@pytest.mark.parametrize("path,body,token,key", [
    ("/releases", {"package": "libz", "version": "1.0.0", "day": 0}, "scanner-token", "a"),
    ("/advisories", {"advisory_id": "A1", "package": "libz",
                      "ranges": [{"introduced": None, "fixed": None}],
                      "severity": 1, "likelihood": 1, "day": 0}, "team-token-t1", "b"),
    ("/deployments/d1/scans", {"day": 0, "packages": []}, "ops-token", "c"),
    ("/deployments/d1/changes", {"day": 0, "criticality": 4}, "feed-token", "d"),
    ("/plans", {"day": 1, "slots": 1}, "feed-token", "e"),
    ("/tokens", {"role": "feed", "token": "x", "day": 0}, "feed-token", "f"),
])
def test_known_token_without_permission_is_403(reset, path, body, token, key):
    response = reset.post(path, token=token, json=body, key=key)
    assert response.status_code == 403, response.text
    assert envelope(response) == "forbidden"


def test_team_may_not_read_another_team_deployment(reset):
    response = reset.get("/deployments/d2", token="team-token-t1")
    assert response.status_code == 404
    assert envelope(response) == "not_found"


def test_team_reads_own_deployment_and_ops_reads_all(reset):
    assert reset.get("/deployments/d1", token="team-token-t1").status_code == 200
    assert reset.get("/deployments/d2", token="ops-token").status_code == 200


def test_only_ops_may_read_summary_and_advisory(reset):
    assert reset.get("/summary", token="ops-token").status_code == 200
    assert reset.get("/summary", token="team-token-t1").status_code == 403
    assert reset.get("/advisories/A1", token="ops-token").status_code == 404


# --- R1.56 - R1.61: tokens -------------------------------------------


def test_token_body_names_exactly_one_selector(reset):
    # neither selector
    response = reset.post("/tokens", token="ops-token", key="tk-1",
                          json={"token": "nt", "day": 0})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"

    # both selectors
    response = reset.post("/tokens", token="ops-token", key="tk-2",
                          json={"role": "feed", "team_id": "t1", "token": "nt", "day": 0})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"

    # extra field
    response = reset.post("/tokens", token="ops-token", key="tk-3",
                          json={"role": "feed", "token": "nt", "day": 0, "nope": 1})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"


def test_unknown_team_is_404(reset):
    response = reset.post("/tokens", token="ops-token", key="tk-4",
                          json={"team_id": "nope", "token": "nt", "day": 0})
    assert response.status_code == 404
    assert envelope(response) == "not_found"


def test_token_taken_including_previously_held(reset):
    first = reset.post("/tokens", token="ops-token", key="tk-5",
                       json={"role": "feed", "token": "feed-2", "day": 0})
    assert first.status_code == 200
    # the old feed token no longer works
    assert reset.get("/deployments/d1", token="feed-token").status_code in (401, 403)
    # the new one acts as the feed caller
    response = reset.post("/releases", token="feed-2", key="tk-6",
                          json={"package": "libz", "version": "1.0.0", "day": 0})
    assert response.status_code == 201, response.text
    # a token any caller holds or has held is refused
    response = reset.post("/tokens", token="ops-token", key="tk-7",
                          json={"role": "scanner", "token": "feed-2", "day": 0})
    assert response.status_code == 409
    assert envelope(response) == "token_taken"


def test_token_answer_does_not_repeat_the_token(reset):
    response = reset.post("/tokens", token="ops-token", key="tk-8",
                          json={"team_id": "t1", "token": "team-token-new", "day": 12})
    assert response.status_code == 200
    body = response.json()
    assert body == {"token": {"team_id": "t1", "day": 12}}, body


# --- R1.62 / R1.64: releases -----------------------------------------


def test_release_lifecycle(reset):
    response = reset.post("/releases", token="feed-token", key="rel-1",
                          json={"package": "libz", "version": "1.2.0", "day": 0})
    assert response.status_code == 201
    assert response.json() == {"release": {"package": "libz", "version": "1.2.0", "day": 0}}
    response = reset.post("/releases", token="feed-token", key="rel-2",
                          json={"package": "libz", "version": "1.2.0", "day": 0})
    assert response.status_code == 409
    assert envelope(response) == "already_released"


# --- R1.65 - R1.73: advisories ---------------------------------------


def test_advisory_lifecycle_and_exploit_flag(reset):
    response = reset.post("/advisories", token="feed-token", key="adv-1",
                          json={"advisory_id": "A1", "package": "libz",
                                "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                                "severity": 75, "likelihood": 120, "day": 3})
    assert response.status_code == 201, response.text
    assert response.json() == {"advisory": {
        "advisory_id": "A1", "package": "libz",
        "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
        "severity": 75, "likelihood": 120,
        "published_day": 3, "exploited_day": None}}

    # a known advisory_id is already_exists
    response = reset.post("/advisories", token="feed-token", key="adv-2",
                          json={"advisory_id": "A1", "package": "libz",
                                "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
                                "severity": 75, "likelihood": 120, "day": 3})
    assert response.status_code == 409
    assert envelope(response) == "already_exists"

    # the package need not have a release yet; the day is not stale because
    # the accepted advisory above already raised the highest day to 3
    response = reset.post("/advisories", token="feed-token", key="adv-3",
                          json={"advisory_id": "A2", "package": "never-released",
                                "ranges": [{"introduced": None, "fixed": None}],
                                "severity": 10, "likelihood": 10, "day": 3})
    assert response.status_code == 201

    response = reset.post("/advisories/A1/exploited", token="feed-token", key="adv-4",
                          json={"day": 9})
    assert response.status_code == 200, response.text
    assert response.json()["advisory"]["exploited_day"] == 9

    response = reset.post("/advisories/A1/exploited", token="feed-token", key="adv-5",
                          json={"day": 10})
    assert response.status_code == 409
    assert envelope(response) == "already_exploited"

    response = reset.get("/advisories/A1", token="ops-token")
    assert response.status_code == 200
    assert response.json()["advisory"]["exploited_day"] == 9


# --- R1.74 - R1.85: scans, deployments and changes -------------------


def test_scan_replaces_packages_and_get_orders_them(seeded):
    seeded.post("/releases", token="feed-token", key="rel-aaa",
                json={"package": "aaa", "version": "1.0.0", "day": 2})
    seeded.post("/releases", token="feed-token", key="rel-libz",
                json={"package": "libz", "version": "1.0.0", "day": 2})
    response = seeded.post("/deployments/d1/scans", token="scanner-token", key="sc-1",
                           json={"day": 4, "packages": [
                               {"package": "libz", "version": "1.0.0"},
                               {"package": "aaa", "version": "1.0.0"}]})
    assert response.status_code == 200, response.text
    deployment = response.json()["deployment"]
    assert deployment["packages"] == [
        {"package": "aaa", "version": "1.0.0"},
        {"package": "libz", "version": "1.0.0"}]
    assert deployment["last_scan_day"] == 4

    # the list replaces everything the deployment runs
    response = seeded.post("/deployments/d1/scans", token="scanner-token", key="sc-2",
                           json={"day": 5, "packages": []})
    assert response.status_code == 200
    deployment = response.json()["deployment"]
    assert deployment["packages"] == []
    assert deployment["last_scan_day"] == 5


def test_scan_unknown_release_and_duplicate_package(seeded):
    response = seeded.post("/deployments/d1/scans", token="scanner-token", key="sc-3",
                           json={"day": 4, "packages": [
                               {"package": "libz", "version": "9.9.9"}]})
    assert response.status_code == 409
    assert envelope(response) == "unknown_release"

    response = seeded.post("/deployments/d1/scans", token="scanner-token", key="sc-4",
                           json={"day": 4, "packages": [
                               {"package": "libz", "version": "1.0.0"},
                               {"package": "libz", "version": "1.0.0"}]})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"


def test_deployment_read_before_first_scan(reset):
    response = reset.get("/deployments/d1", token="team-token-t1")
    assert response.status_code == 200
    deployment = response.json()["deployment"]
    assert deployment["last_scan_day"] is None
    assert deployment["packages"] == []


def test_change_takes_effect_from_its_day(seeded):
    response = seeded.post("/deployments/d1/changes", token="ops-token", key="ch-1",
                           json={"day": 6, "criticality": 5, "windows": [1, 4]})
    assert response.status_code == 200, response.text
    deployment = response.json()["deployment"]
    assert deployment["criticality"] == 5
    assert deployment["windows"] == [1, 4]


def test_change_needs_day_and_at_least_one_value(seeded):
    response = seeded.post("/deployments/d1/changes", token="ops-token", key="ch-2",
                           json={"criticality": 5})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"

    response = seeded.post("/deployments/d1/changes", token="ops-token", key="ch-3",
                           json={"day": 1})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"


def test_change_validation_of_criticality_and_windows(seeded):
    response = seeded.post("/deployments/d1/changes", token="ops-token", key="ch-4",
                           json={"day": 1, "criticality": 9})
    assert response.status_code == 422
    response = seeded.post("/deployments/d1/changes", token="ops-token", key="ch-5",
                           json={"day": 1, "windows": [7]})
    assert response.status_code == 422
    response = seeded.post("/deployments/d1/changes", token="ops-token", key="ch-6",
                           json={"day": 1, "windows": []})
    assert response.status_code == 422


# --- R1.94 - R1.98: the exposure page -------------------------------


def test_exposure_query_validation(reset):
    response = reset.get("/exposures", token="ops-token", params={"limit": 0})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"

    response = reset.get("/exposures", token="ops-token", params={"limit": 501})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"

    response = reset.get("/exposures", token="ops-token", params={"after": "not-two-ids"})
    assert response.status_code == 422
    assert envelope(response) == "validation_failed"

    response = reset.get("/exposures", token="ops-token", params={"deployment_id": "nope"})
    assert response.status_code == 404
    assert envelope(response) == "not_found"

    response = reset.get("/exposures", token="team-token-t1", params={"deployment_id": "d2"})
    assert response.status_code == 404
    assert envelope(response) == "not_found"
