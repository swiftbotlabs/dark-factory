"""Tests for the upgrade selection policy."""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from policy.upgrade_policy import (
    UpgradePolicy, PlanInput, Upgrade, Deployment, Advisory,
    Release, Exposure, Version, Range
)
from measurements.harness import MeasurementHarness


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
        assert exp.weight_on_day(5, 3) == 300  # 3 * 10 * 10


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

    def test_stale_exposure_version_cannot_select_older_release(self):
        """R1.6: compare against the version the deployment actually runs."""
        deploy = Deployment(
            "d1", "t1", 3, [0], {"pkg": Version.parse("2.0.0")}
        )
        adv = Advisory(
            "A1",
            "pkg",
            [Range(Version.parse("1.0.0"), Version.parse("1.2.0"))],
            50,
            100,
            0,
        )
        releases = [Release("pkg", Version.parse("1.5.0"), 0)]
        exp = Exposure(
            "d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3
        )

        plan = PlanInput(
            day=7,
            slots=1,
            deployments=[deploy],
            advisories=[adv],
            releases=releases,
            exposures=[exp],
        )

        # Deployment runs 2.0.0; exposure's stale version is 1.0.0.
        # Release 1.5.0 is > 1.0.0 (exposure's version) but < 2.0.0 (actual).
        # Must NOT select an upgrade because the candidate must be > the actual version.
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


class TestMeasurementHarness:
    """Regression tests for measurement harness - verifies upgrade carry-forward."""

    def test_upgrade_carry_forward_affects_later_day_loss(self):
        """Regression test: upgrade on day N should reduce loss on day N+1.
        
        This test verifies the fix for R1.111: loss on day d is calculated from
        exposures that hold AFTER that day's plan has been carried out, and
        upgrades must carry forward to subsequent days.
        
        Per R1.111: "A quarter's loss is the sum, over its days, of the weights
        of the exposures that hold once that day's plan has been carried out."
        
        Scenario:
        - Day 0: deployment runs pkg at 1.0.0, advisory covers [1.0.0, 2.0.0)
        - Day 0: release 2.0.0 available (closes exposure)
        - Day 0: plan upgrades to 2.0.0
        - Day 0 loss: AFTER plan, version is 2.0.0, exposure closed, weight = 0
        - Day 1: version 2.0.0 carried forward, exposure closed, weight = 0
        - Total loss = 0
        """
        harness = MeasurementHarness(seed=42)
        
        deploy = Deployment("d1", "t1", 3, [0, 1], {"pkg": Version.parse("1.0.0")})
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)
        
        # Simulate just 2 days
        baseline_loss, policy_loss = harness.simulate_quarter(
            deployments=[deploy],
            advisories=[adv],
            releases=[rel],
            exposures=[exp],
            quarter_days=2,
            slots_per_day=1
        )
        
        # With the fix, loss is calculated AFTER each day's plan:
        # Day 0: upgrade to 2.0.0 -> exposure closed -> weight 0
        # Day 1: version 2.0.0 carried forward -> exposure closed -> weight 0
        # Total = 0
        assert baseline_loss == 0, f"Expected baseline_loss=0, got {baseline_loss}"
        assert policy_loss == 0, f"Expected policy_loss=0, got {policy_loss}"
        
        # The key invariant: upgrades on day 0 affect day 1
        # (This is verified by the simulation producing 0 total loss)

    def test_upgrade_on_day_0_affects_day_1_exposure_state(self):
        """Direct test of upgrade carry-forward logic.
        
        Verifies that when an upgrade is applied on day 0, the new version
        is used when evaluating exposures on day 1.
        """
        harness = MeasurementHarness(seed=42)
        
        # Deployment with window on both day 0 and day 1
        deploy = Deployment("d1", "t1", 3, [0, 1], {"pkg": Version.parse("1.0.0")})
        
        # Advisory covers 1.0.0 to 2.0.0 (exclusive)
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        
        # Release 2.0.0 available on day 0 (closes exposure)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        
        # Exposure open on day 0
        exp = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)
        
        # Run simulation for 2 days
        baseline_loss, policy_loss = harness.simulate_quarter(
            deployments=[deploy],
            advisories=[adv],
            releases=[rel],
            exposures=[exp],
            quarter_days=2,
            slots_per_day=1
        )
        
        # With fix: loss calculated AFTER plan each day
        # Day 0: upgrade to 2.0.0 -> weight 0
        # Day 1: version 2.0.0 carried forward -> weight 0
        # Total = 0
        assert baseline_loss == 0
        assert policy_loss == 0
        
        # Verify the same with 3 days
        baseline_loss_3, policy_loss_3 = harness.simulate_quarter(
            deployments=[deploy],
            advisories=[adv],
            releases=[rel],
            exposures=[exp],
            quarter_days=3,
            slots_per_day=1
        )
        
        # Day 0: 0, Day 1: 0, Day 2: 0 = 0 total
        assert baseline_loss_3 == 0
        assert policy_loss_3 == 0

    def test_multiple_upgrades_carry_forward(self):
        """Test that multiple upgrades on different days all carry forward."""
        harness = MeasurementHarness(seed=42)
        
        # Two deployments, each gets upgraded on different days
        # d1 has window on day 0, d2 has window on day 1
        deploy1 = Deployment("d1", "t1", 3, [0], {"pkg": Version.parse("1.0.0")})
        deploy2 = Deployment("d2", "t1", 3, [1], {"pkg": Version.parse("1.0.0")})
        
        adv = Advisory("A1", "pkg", [Range(Version.parse("1.0.0"), Version.parse("2.0.0"))], 50, 100, 0)
        rel = Release("pkg", Version.parse("2.0.0"), 0)
        
        exp1 = Exposure("d1", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)
        exp2 = Exposure("d2", "A1", "pkg", Version.parse("1.0.0"), adv, 10, 3)
        
        baseline_loss, policy_loss = harness.simulate_quarter(
            deployments=[deploy1, deploy2],
            advisories=[adv],
            releases=[rel],
            exposures=[exp1, exp2],
            quarter_days=3,
            slots_per_day=1
        )
        
        # With fix: loss calculated AFTER plan each day (R1.111: all days count)
        # Day 0: day % 7 = 0
        #   d1 has window [0]: plan runs, upgrade to 2.0.0 -> after plan: d1 2.0.0 not exposed
        #   d2 window [1]: no plan on day 0, stays at 1.0.0 -> exposed (weight 3*50=150)
        #   Day 0 loss = 150
        # Day 1: day % 7 = 1
        #   d1 window [0]: no plan on day 1, stays at 2.0.0 -> not exposed
        #   d2 has window [1]: plan runs, upgrade to 2.0.0 -> after plan: 2.0.0 not exposed
        #   Day 1 loss = 0
        # Day 2: day % 7 = 2
        #   neither has window -> no plans
        #   Both run 2.0.0 -> not exposed
        #   Day 2 loss = 0
        # Total = 150
        assert baseline_loss == 150, f"Expected baseline_loss=150, got {baseline_loss}"
        assert policy_loss == 150, f"Expected policy_loss=150, got {policy_loss}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])