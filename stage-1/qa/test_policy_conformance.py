"""Tests for the Stage 1 policy conformance and measurement evidence."""

from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from policy.upgrade_policy import (  # noqa: E402
    Advisory,
    Deployment,
    Exposure,
    PlanInput,
    Range,
    Release,
    UpgradePolicy,
    Version,
)


def deployment(deployment_id: str, windows: list[int], packages: dict[str, Version]) -> Deployment:
    return Deployment(deployment_id, "t1", 3, windows, packages)


def advisory(advisory_id: str, severity: int = 75, fixed: str = "2.0.0") -> Advisory:
    return Advisory(advisory_id, "libz", [Range(Version.parse("1.0.0"), Version.parse(fixed))], severity, 120, 0)


def test_policy_uses_only_window_eligible_newer_released_versions():
    current = Version.parse("1.0.0")
    dep = deployment("d1", [0], {"libz": current})
    adv = advisory("A1")
    exposure = Exposure("d1", "A1", "libz", current, adv, 10, 3)
    releases = [
        Release("libz", Version.parse("0.9.0"), 0),
        Release("libz", Version.parse("1.1.0"), 0),
        Release("libz", Version.parse("2.0.0"), 0),
    ]
    upgrades = UpgradePolicy().select_upgrades(PlanInput(7, 4, [dep], [adv], releases, [exposure]))
    assert [(u.deployment_id, u.package, str(u.version)) for u in upgrades] == [("d1", "libz", "2.0.0")]


def test_policy_respects_slots_and_deployment_package_pair_limit():
    current = Version.parse("1.0.0")
    dep = deployment("d1", [0], {"libz": current})
    adv1 = advisory("A1", 90)
    adv2 = advisory("A2", 80)
    exposures = [
        Exposure("d1", "A1", "libz", current, adv1, 10, 3),
        Exposure("d1", "A2", "libz", current, adv2, 10, 3),
    ]
    releases = [Release("libz", Version.parse("2.0.0"), 0)]
    upgrades = UpgradePolicy().select_upgrades(PlanInput(7, 2, [dep], [adv1, adv2], releases, exposures))
    assert len(upgrades) == 1


def test_policy_stops_before_duplicate_pair_even_with_free_slot():
    current = Version.parse("1.0.0")
    dep = deployment("d1", [0], {"libz": current})
    adv1 = advisory("A1", 90)
    adv2 = advisory("A2", 80)
    exposures = [
        Exposure("d1", "A1", "libz", current, adv1, 10, 3),
        Exposure("d1", "A2", "libz", current, adv2, 10, 3),
    ]
    releases = [Release("libz", Version.parse("2.0.0"), 0)]
    upgrades = UpgradePolicy().select_upgrades(PlanInput(7, 2, [dep], [adv1, adv2], releases, exposures))
    assert len(upgrades) == 1


def test_policy_closes_only_with_version_outside_every_range():
    current = Version.parse("1.0.0")
    dep = deployment("d1", [0], {"libz": current})
    adv = Advisory("A1", "libz", [Range(Version.parse("1.0.0"), Version.parse("3.0.0"))], 75, 120, 0)
    exposure = Exposure("d1", "A1", "libz", current, adv, 10, 3)
    releases = [Release("libz", Version.parse("2.0.0"), 0)]
    upgrades = UpgradePolicy().select_upgrades(PlanInput(7, 4, [dep], [adv], releases, [exposure]))
    assert upgrades == []


def test_measurement_harness_is_deterministic_at_volume():
    harness_path = Path(__file__).parent.parent / "measurements" / "harness.py"
    spec = importlib.util.spec_from_file_location("qa_measurement_harness", harness_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    source = harness_path.read_text()
    source = source.replace("from ..policy.upgrade_policy import", "from policy.upgrade_policy import")
    exec(compile(source, str(harness_path), "exec"), module.__dict__)
    MeasurementHarness = module.MeasurementHarness

    started = time.monotonic()
    harness = MeasurementHarness(seed=4242)
    first = harness.run_seeded_quarters(num_quarters=1, num_deployments=300, num_advisories=600, quarter_days=90)
    second = harness.run_seeded_quarters(num_quarters=1, num_deployments=300, num_advisories=600, quarter_days=90)
    elapsed = time.monotonic() - started
    assert first == second
    assert first[0].deployments == 300
    assert first[0].advisories == 600
    assert elapsed < 60
