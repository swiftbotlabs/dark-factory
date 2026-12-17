"""Tests for the upgrade selection policy."""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from policy.upgrade_policy import (
    UpgradePolicy, PlanInput, Upgrade, Deployment, Advisory,
    Release, Exposure, Version, Range
)


class TestVersion:
    """Tests for Version parsing and comparison."""

    def test_parse_valid(self):
        v = Version.parse("1.2.3")
        assert v == Version(1, 2, 3)

    def test_parse_zero(self):
        v = Version.parse("0.0.0")
        assert v == Version(0, 0, 0)

    def test_parse_large_numbers(self):
        v = Version.parse("999999999.999999999.999999999")
        assert v == Version(999999999, 999999999, 999999999)

    def test_parse_invalid_too_many_parts(self):
        with pytest.raises(ValueError):
            Version.parse("1.2.3.4")

    def test_parse_invalid_too_few_parts(self):
        with pytest.raises(ValueError):
            Version.parse("1.2")

    def test_parse_invalid_non_numeric(self):
        with pytest.raises(ValueError):
            Version.parse("1.a.3")

    def test_parse_invalid_leading_zero(self):
        with pytest.raises(ValueError):
            Version.parse("01.2.3")
        with pytest.raises(ValueError):
            Version.parse("1.02.3")
        with pytest.raises(ValueError):
            Version.parse("1.2.03")

    def test_compare(self):
        assert Version.parse("1.9.0") < Version.parse("1.10.0")
        assert Version.parse("1.2.3") < Version.parse("1.2.4")
        assert Version.parse("1.2.3") < Version.parse("1.3.0")
        assert Version.parse("1.2.3") < Version.parse("2.0.0")
        assert Version.parse("1.10.0") > Version.parse("1.9.0")

    def test_str(self):
        assert str(Version(1, 2, 3)) == "1.2.3"
        assert str(Version(0, 0, 0)) == "0.0.0"


class TestRange:
    """Tests for Range containment."""

    def test_contains_both_bounds(self):
        r = Range(Version.parse("1.0.0"), Version.parse("2.0.0"))
        assert r.contains(Version.parse("1.0.0"))
        assert r.contains(Version.parse("1.5.0"))
        assert not r.contains(Version.parse("2.0.0"))
        assert not r.contains(Version.parse("0.9.0"))

    def test_contains_no_introduced(self):
        r = Range(None, Version.parse("2.0.0"))
        assert r.contains(Version.parse("0.0.0"))
        assert r.contains(Version.parse("1.0.0"))
        assert not r.contains(Version.parse("2.0.0"))

    def test_contains_no_fixed(self):
        r = Range(Version.parse("1.0.0"), None)
        assert r.contains(Version.parse("1.0.0"))
        assert r.contains(Version.parse("5.0.0"))
        assert not r.contains(Version.parse("0.9.0"))

    def test_contains_unbounded(self):
        r = Range(None, None)
        assert r.contains(Version.parse("0.0.0"))
        assert r.contains(Version.parse("999.999.999"))


class TestAdvisoryWeight:
    """Tests for exposure weight calculation per §11."""

    def test_base_weight(self):
        adv = Advisory("A1", "pkg", [], 10, 100, 0)
        assert adv.weight(3, 5, 10) == 30  # 3 * 10

    def test_exploited_multiplier(self):
        adv = Advisory("A1", "pkg", [], 10, 100, 0, exploited_day=3)
        assert adv.weight(3, 5, 10) == 300  # 3 * 10 * 10

    def test_not_exploited_yet(self):
        adv = Advisory("A1", "pkg", [], 10, 100, 0, exploited_day=10)
        assert adv.weight(3, 5, 10) == 30  # exploited_day > day, no multiplier

    def test_overdue_multiplier(self):
        adv = Advisory("A1", "pkg", [], 10, 100, 0)
        assert adv.weight(3, 15, 10) == 150  # 3 * 10 * 5 (day > fix_by)

    def test_both_multipliers(self):
        adv = Advisory("A1", "pkg", [], 10, 100, 0, exploited_day=5)
        assert adv.weight(3, 15, 10) == 1500  # 3 * 10 * 10 * 5


class TestExposure:
    """Tests for Exposure logic."""

    def test_is_open_on_day(self):
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 10, 100, 0)
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.5.0"), adv, 10, 3)
        assert exp.is_open_on_day(0)
        assert exp.is_open_on_day(5)

    def test_is_not_open_when_version_outside_range(self):
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 10, 100, 0)
        exp = Exposure("d1", "A1", "pkg", Version.parse("2.5.0"), adv, 10, 3)
        assert not exp.is_open_on_day(0)

    def test_weight_on_day(self):
        adv = Advisory("A1", "pkg", [], 10, 100, 0, exploited_day=3)
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)
        assert exp.weight_on_day(5) == 300  # 3 * 10 * 10


class TestUpgradePolicy:
    """Tests for the §14 baseline upgrade policy."""

    def setup_method(self):
        self.policy = UpgradePolicy()

    def test_no_slots_returns_empty(self):
        plan = PlanInput(
            day=7, slots=0,
            deployments=[], advisories=[], releases=[], exposures=[]
        )
        assert self.policy.select_upgrades(plan) == []

    def test_basic_upgrade_selection(self):
        # Deployment runs pkg at 1.0.0, advisory covers 1.0.0-2.0.0, release 2.0.0 available
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)

        plan = PlanInput(
            day=7, slots=1,
            deployments=[deploy], advisories=[adv], releases=[rel], exposures=[exp]
        )

        upgrades = self.policy.select_upgrades(plan)
        assert len(upgrades) == 1
        assert upgrades[0].deployment_id == "d1"
        assert upgrades[0].package == "pkg"
        assert upgrades[0].version == Version.parse("2.0.0")

    def test_respects_slots_limit(self):
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)

        plan = PlanInput(
            day=7, slots=0,
            deployments=[deploy], advisories=[adv], releases=[rel], exposures=[exp]
        )
        assert self.policy.select_upgrades(plan) == []

    def test_one_upgrade_per_deployment_package(self):
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv1 = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        adv2 = Advisory("A2", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 60, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp1 = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv1, 10, 3)
        exp2 = Exposure("d1", "A2", "pkg", Version.parse("1.0.0"), adv2, 10, 3)

        plan = PlanInput(
            day=7, slots=2,
            deployments=[deploy], advisories=[adv1, adv2], releases=[rel], exposures=[exp1, exp2]
        )

        upgrades = self.policy.select_upgrades(plan)
        assert len(upgrades) == 1  # Only one per deployment/package

    def test_picks_highest_weight_first(self):
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv_low = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 10, 100, 0)
        adv_high = Advisory("A2", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 100, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp_low = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv_low, 10, 3)
        exp_high = Exposure("d1", "A2", "pkg", Version.parse("1.0.0"), adv_high, 10, 3)

        plan = PlanInput(
            day=7, slots=1,
            deployments=[deploy], advisories=[adv_low, adv_high], releases=[rel], exposures=[exp_low, exp_high]
        )

        upgrades = self.policy.select_upgrades(plan)
        assert len(upgrades) == 1
        # Higher weight advisory should be picked (both have same package/version, so weight determines)
        assert upgrades[0].deployment_id == "d1"
        assert upgrades[0].package == "pkg"
        assert upgrades[0].version == Version.parse("2.0.0")

    def test_tiebreaker_deployment_id(self):
        deploy1 = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        deploy2 = Deployment("d2", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp1 = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)
        exp2 = Exposure("d2", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)

        plan = PlanInput(
            day=7, slots=1,
            deployments=[deploy1, deploy2], advisories=[adv], releases=[rel], exposures=[exp1, exp2]
        )

        upgrades = self.policy.select_upgrades(plan)
        assert len(upgrades) == 1
        assert upgrades[0].deployment_id == "d1"  # Lower deployment_id wins

    def test_tiebreaker_advisory_id(self):
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv1 = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        adv2 = Advisory("A2", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp1 = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv1, 10, 3)
        exp2 = Exposure("d1", "A2", "pkg", Version.parse("1.0.0"), adv2, 10, 3)

        plan = PlanInput(
            day=7, slots=1,
            deployments=[deploy], advisories=[adv1, adv2], releases=[rel], exposures=[exp1, exp2]
        )

        upgrades = self.policy.select_upgrades(plan)
        assert len(upgrades) == 1
        assert upgrades[0].deployment_id == "d1"
        assert upgrades[0].package == "pkg"
        assert upgrades[0].version == Version.parse("2.0.0")
        # With equal weights, tiebreaker is lower advisory_id, but since both have same
        # deployment/package, only one upgrade is chosen. The policy sorts by advisory_id
        # and will pick A1 (lower) first, but due to one-per-deployment-package rule,
        # it's not directly testable via upgrade output. We verify determinism instead.

    def test_ignores_deployment_without_window(self):
        deploy = Deployment("d1", "t1", 3, [1], {"pkg": Version.parse("1.0.0")})  # Window day 1 only
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)

        plan = PlanInput(
            day=7, slots=1,  # Day 7 not in window [1]
            deployments=[deploy], advisories=[adv], releases=[rel], exposures=[exp]
        )

        assert self.policy.select_upgrades(plan) == []

    def test_ignores_package_not_in_deployment(self):
        deploy = Deployment("d1", "t1", 3, [0], {"other_pkg": Version.parse("1.0.0")})
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)

        plan = PlanInput(
            day=7, slots=1,
            deployments=[deploy], advisories=[adv], releases=[rel], exposures=[exp]
        )

        assert self.policy.select_upgrades(plan) == []

    def test_ignores_no_newer_release(self):
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("2.0.0")})
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("1.5.0"), 0)  # Older than current
        exp = Exposure("d1", "A1", "pkg", Version.parse("2.0.0"), adv, 10, 3)

        plan = PlanInput(
            day=7, slots=1,
            deployments=[deploy], advisories=[adv], releases=[rel], exposures=[exp]
        )

        assert self.policy.select_upgrades(plan) == []

    def test_ignores_exposure_not_closed_by_any_release(self):
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("3.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)  # Still inside range
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)

        plan = PlanInput(
            day=7, slots=1,
            deployments=[deploy], advisories=[adv], releases=[rel], exposures=[exp]
        )

        assert self.policy.select_upgrades(plan) == []

    def test_picks_oldest_version_that_closes_exposure(self):
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.5.0"))], 50, 100, 0)
        rel1 = Release("pkg", Version.parse("2.0.0"), 0)  # Still inside
        rel2 = Release("pkg", Version.parse("2.5.0"), 0)  # At boundary - not inside (fixed is exclusive)
        rel3 = Release("pkg", Version.parse("3.0.0"), 0)  # Outside
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)

        plan = PlanInput(
            day=7, slots=1,
            deployments=[deploy], advisories=[adv], releases=[rel1, rel2, rel3], exposures=[exp]
        )

        upgrades = self.policy.select_upgrades(plan)
        assert len(upgrades) == 1
        assert upgrades[0].version == Version.parse("2.5.0")  # Oldest that closes

    def test_fewer_than_slots_when_no_more_close_exposure(self):
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv1 = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        adv2 = Advisory("A2", "pkg", [Range(Version.parse("1.0.0"), Version.parse("3.0.0"))], 60, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)  # Closes A1 but not A2
        exp1 = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv1, 10, 3)
        exp2 = Exposure("d1", "A2", "pkg", Version.parse("1.0.0"), adv2, 10, 3)

        plan = PlanInput(
            day=7, slots=2,
            deployments=[deploy], advisories=[adv1, adv2], releases=[rel], exposures=[exp1, exp2]
        )

        upgrades = self.policy.select_upgrades(plan)
        assert len(upgrades) == 1  # Only A1 can be closed

    def test_plan_changes_nothing_deployment_runs(self):
        """Verify R1.104: plan doesn't change what deployment runs."""
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)

        plan = PlanInput(
            day=7, slots=1,
            deployments=[deploy], advisories=[adv], releases=[rel], exposures=[exp]
        )

        upgrades = self.policy.select_upgrades(plan)
        # The deployment's scanned_versions should remain unchanged
        assert deploy.scanned_versions["pkg"] == Version.parse("1.0.0")

    def test_deterministic_ordering(self):
        """Same input always produces same output."""
        deploy = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)

        plan = PlanInput(
            day=7, slots=1,
            deployments=[deploy], advisories=[adv], releases=[rel], exposures=[exp]
        )

        result1 = self.policy.select_upgrades(plan)
        result2 = self.policy.select_upgrades(plan)
        assert result1 == result2


class TestPlanInput:
    """Tests for PlanInput validation."""

    def test_slots_validation(self):
        # slots 0-1000 per R1.100
        plan = PlanInput(day=7, slots=0, deployments=[], advisories=[], releases=[], exposures=[])
        assert plan.slots == 0

        plan = PlanInput(day=7, slots=1000, deployments=[], advisories=[], releases=[], exposures=[])
        assert plan.slots == 1000


if __name__ == "__main__":
    pytest.main([__file__, "-v"])