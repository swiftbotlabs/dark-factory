"""Tester-owned conformance checks for the Stage 1 Analyst policy and harness.

These checks are derived from factory/SPEC.md, not from the shipped sample checks.
"""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import measurements.harness as harness_module
from measurements.harness import MeasurementHarness
from policy.upgrade_policy import (
    Advisory,
    Deployment,
    Exposure,
    PlanInput,
    Range,
    Release,
    Upgrade,
    UpgradePolicy,
    Version,
)


def test_upgrade_must_be_newer_than_version_deployment_actually_runs_not_stale_exposure():
    """R1.6: the target must be newer than the version the deployment ACTUALLY runs,
    not the (possibly stale) version recorded on the exposure.

    The deployment runs 2.0.0, which lies inside the advisory range [2.0.0, 3.0.0),
    so the exposure is open. The exposure's stale current_version is 1.0.0.
    Release 1.5.0 is newer than the stale 1.0.0 but NOT newer than the running 2.0.0,
    so it must NOT be selected. Release 3.5.0 is newer than 2.0.0 and outside every
    range, so it is the only valid target.
    """
    actual = Version.parse("2.0.0")
    deployment = Deployment("d1", "t1", 3, [0], {"pkg": actual})
    advisory = Advisory(
        "A1",
        "pkg",
        [Range(Version.parse("2.0.0"), Version.parse("3.0.0"))],
        50,
        100,
        0,
    )
    stale_exposure = Exposure(
        "d1", "A1", "pkg", Version.parse("1.0.0"), advisory, 10, 3
    )

    upgrades = UpgradePolicy().select_upgrades(
        PlanInput(
            day=7,
            slots=1,
            deployments=[deployment],
            advisories=[advisory],
            releases=[
                Release("pkg", Version.parse("1.5.0"), 0),
                Release("pkg", Version.parse("3.5.0"), 0),
            ],
            exposures=[stale_exposure],
        )
    )

    assert upgrades == [
        Upgrade("d1", "pkg", Version.parse("3.5.0"))
    ], f"R1.6: expected only 3.5.0 (newer than running 2.0.0), got " \
       f"{[(u.deployment_id, u.package, str(u.version)) for u in upgrades]}"


def test_upgrade_must_be_released_by_plan_day():
    """R1.6: the target must already be released on the plan's day."""
    current = Version.parse("1.0.0")
    deployment = Deployment("d1", "t1", 3, [0], {"libz": current})
    advisory = Advisory(
        "A1",
        "libz",
        [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))],
        75,
        120,
        0,
    )
    exposure = Exposure(
        "d1", "A1", "libz", current, advisory, 10, 3
    )

    upgrades = UpgradePolicy().select_upgrades(
        PlanInput(
            day=7,
            slots=1,
            deployments=[deployment],
            advisories=[advisory],
            releases=[Release("libz", Version.parse("2.0.0"), 8)],
            exposures=[exposure],
        )
    )

    assert upgrades == []


def test_weight_uses_deployment_criticality_on_weighing_day():
    """R1.107: weight uses the deployment's criticality on that day."""
    advisory = Advisory("A1", "libz", [], 10, 120, 0)
    exposure = Exposure(
        "d1", "A1", "libz", Version.parse("1.0.0"), advisory, 20, 1
    )
    deployment = Deployment(
        "d1", "t1", 5, [0], {"libz": Version.parse("1.0.0")}
    )

    assert deployment.criticality == 5
    assert exposure.weight_on_day(5) == 50


@pytest.mark.parametrize(
    ("criticality", "severity", "exploited_day", "day", "fix_by", "expected"),
    [
        (1, 0, None, 0, 180, 0),
        (3, 10, None, 5, 15, 30),
        (3, 10, 5, 5, 15, 300),
        (3, 10, None, 16, 15, 150),
        (3, 10, 5, 16, 15, 1500),
    ],
)
def test_exposure_weight_arithmetic(
    criticality, severity, exploited_day, day, fix_by, expected
):
    """R1.106: weight has the exact two conditional multipliers."""
    advisory = Advisory(
        "A1", "libz", [], severity, 120, 0, exploited_day=exploited_day
    )
    exposure = Exposure(
        "d1", "A1", "libz", Version.parse("1.0.0"), advisory, fix_by, criticality
    )
    assert exposure.weight_on_day(day) == expected


def test_policy_selection_is_deterministic_under_fifty_concurrent_calls():
    """R1.3/R1.17: concurrent calls use one deterministic pure policy."""
    current = Version.parse("1.0.0")
    deployment = Deployment("d1", "t1", 3, [0], {"libz": current})
    advisory = Advisory(
        "A1",
        "libz",
        [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))],
        75,
        120,
        0,
    )
    exposure = Exposure(
        "d1", "A1", "libz", current, advisory, 10, 3
    )
    plan_input = PlanInput(
        day=7,
        slots=1,
        deployments=[deployment],
        advisories=[advisory],
        releases=[Release("libz", Version.parse("2.0.0"), 0)],
        exposures=[exposure],
    )
    policy = UpgradePolicy()

    def select(_):
        return [
            (u.deployment_id, u.package, str(u.version))
            for u in policy.select_upgrades(plan_input)
        ]

    with ThreadPoolExecutor(max_workers=50) as pool:
        results = list(pool.map(select, range(50)))

    assert results == [[("d1", "libz", "2.0.0")]] * 50


def test_quarter_loss_counts_open_exposure_on_non_window_day():
    """R1.111: loss sums every day on which an exposure still holds."""
    deployment = Deployment(
        "d1", "t1", 3, [0], {"libz": Version.parse("1.0.0")}
    )
    advisory = Advisory(
        "A1",
        "libz",
        [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))],
        10,
        120,
        0,
    )
    exposure = Exposure(
        "d1", "A1", "libz", Version.parse("1.0.0"), advisory, 10, 3
    )
    harness = MeasurementHarness(seed=42)

    baseline_loss, policy_loss = harness.simulate_quarter(
        deployments=[deployment],
        advisories=[advisory],
        releases=[Release("libz", Version.parse("2.0.0"), 0)],
        exposures=[exposure],
        quarter_days=2,
        slots_per_day=0,
    )

    # Day 0 and day 1 each retain an open exposure of weight 3*10.
    assert baseline_loss == 60
    assert policy_loss == 60


def test_harness_fix_by_uses_exact_severity_bands():
    """R1.91/R1.106/R1.111: measured weights use the required fix-by day."""
    harness = MeasurementHarness(seed=42)
    _, advisories, _, exposures = harness.generate_quarter(
        num_teams=5,
        num_deployments=50,
        num_packages=20,
        num_releases_per_package=10,
        num_advisories=50,
        quarter_days=90,
    )
    by_id = {advisory.advisory_id: advisory for advisory in advisories}

    def expected_fix_by(severity: int) -> int:
        if severity >= 90:
            return 7
        if severity >= 70:
            return 30
        if severity >= 40:
            return 90
        return 180

    assert exposures
    for exposure in exposures:
        advisory = by_id[exposure.advisory_id]
        assert exposure.fix_by == advisory.day + expected_fix_by(advisory.severity)
