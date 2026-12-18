"""Measurement harness for comparing policy loss against baseline."""

from __future__ import annotations
import json
import random
import sys
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

# Add stage-1 to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from policy.upgrade_policy import (
    UpgradePolicy, PlanInput, Upgrade, Deployment, Advisory,
    Release, Exposure, Version, Range
)


@dataclass
class QuarterResult:
    """Result of a quarter simulation."""
    seed: int
    baseline_loss: int
    policy_loss: int
    days: int
    deployments: int
    advisories: int


class MeasurementHarness:
    """Harness to measure policy performance against §14 baseline over seeded quarters."""

    def __init__(self, seed: int = 42):
        self.seed = seed
        self.rng = random.Random(seed)
        self.policy = UpgradePolicy()

    def generate_quarter(
        self,
        num_teams: int = 5,
        num_deployments: int = 50,
        num_packages: int = 20,
        num_releases_per_package: int = 10,
        num_advisories: int = 50,
        quarter_days: int = 90,
    ) -> tuple[
        list[Deployment],
        list[Advisory],
        list[Release],
        list[Exposure]
    ]:
        """Generate a synthetic quarter scenario."""
        # Generate teams
        teams = [f"team_{i}" for i in range(num_teams)]

        # Generate packages
        packages = [f"pkg_{i}" for i in range(num_packages)]

        # Generate releases for each package
        releases: list[Release] = []
        for pkg in packages:
            versions = []
            for _ in range(num_releases_per_package):
                major = self.rng.randint(1, 5)
                minor = self.rng.randint(0, 20)
                patch = self.rng.randint(0, 20)
                versions.append(Version(major, minor, patch))
            versions = sorted(set(versions))
            for v in versions:
                day = self.rng.randint(0, quarter_days - 30)
                releases.append(Release(pkg, v, day))

        # Generate deployments
        deployments: list[Deployment] = []
        for i in range(num_deployments):
            team = self.rng.choice(teams)
            criticality = self.rng.randint(1, 5)
            windows = self.rng.sample(range(7), self.rng.randint(1, 3))
            # Assign random packages to deployment (up to 30 per R1.18)
            deploy_packages = self.rng.sample(packages, self.rng.randint(1, min(30, num_packages)))
            scanned_versions = {}
            for pkg in deploy_packages:
                pkg_releases = [r for r in releases if r.package == pkg]
                if pkg_releases:
                    scanned_versions[pkg] = self.rng.choice(pkg_releases).version
            deployments.append(Deployment(
                deployment_id=f"deploy_{i}",
                team_id=team,
                criticality=criticality,
                windows=sorted(windows),
                scanned_versions=scanned_versions
            ))

        # Generate advisories
        advisories: list[Advisory] = []
        for i in range(num_advisories):
            pkg = self.rng.choice(packages)
            # Create ranges
            num_ranges = self.rng.randint(1, 3)
            ranges: list[Range] = []
            for _ in range(num_ranges):
                # Pick a version range
                pkg_releases = [r for r in releases if r.package == pkg]
                if not pkg_releases:
                    continue
                introduced_ver = self.rng.choice(pkg_releases).version
                fixed_ver = Version(
                    introduced_ver.major + self.rng.randint(1, 3),
                    self.rng.randint(0, 20),
                    self.rng.randint(0, 20)
                )
                if fixed_ver <= introduced_ver:
                    fixed_ver = Version(introduced_ver.major + 1, 0, 0)
                ranges.append(Range(introduced_ver, fixed_ver))

            severity = self.rng.randint(1, 100)
            likelihood = self.rng.randint(1, 1000)
            day = self.rng.randint(0, quarter_days - 1)
            exploited_day = None
            if self.rng.random() < 0.1:
                exploited_day = self.rng.randint(day, quarter_days - 1)

            advisories.append(Advisory(
                advisory_id=f"adv_{i}",
                package=pkg,
                ranges=ranges,
                severity=severity,
                likelihood=likelihood,
                day=day,
                exploited_day=exploited_day
            ))

        # Generate exposures based on deployments and advisories
        exposures: list[Exposure] = []
        for deploy in deployments:
            for adv in advisories:
                if adv.package not in deploy.scanned_versions:
                    continue
                current_ver = deploy.scanned_versions[adv.package]
                # Check if current version is in any advisory range
                exposed = False
                for r in adv.ranges:
                    if r.contains(current_ver):
                        exposed = True
                        break
                if not exposed:
                    continue

                # Exposure opens on max(adv.day, scan_day) - simplified to adv.day
                # fix_by per R1.91: opened_day + {7 if severity>=90, 30 if 70..89, 90 if 40..69, 180 below 40}
                if adv.severity >= 90:
                    fix_by_offset = 7
                elif adv.severity >= 70:
                    fix_by_offset = 30
                elif adv.severity >= 40:
                    fix_by_offset = 90
                else:
                    fix_by_offset = 180
                fix_by = adv.day + fix_by_offset
                exposures.append(Exposure(
                    deployment_id=deploy.deployment_id,
                    advisory_id=adv.advisory_id,
                    package=adv.package,
                    current_version=current_ver,
                    advisory=adv,
                    fix_by=fix_by,
                    criticality=deploy.criticality
                ))

        return deployments, advisories, releases, exposures

    def simulate_quarter(
        self,
        deployments: list[Deployment],
        advisories: list[Advisory],
        releases: list[Release],
        exposures: list[Exposure],
        quarter_days: int = 90,
        slots_per_day: int = 10,
    ) -> tuple[int, int]:
        """Simulate a quarter, returning (baseline_loss, policy_loss).

        Since our policy IS the baseline (§14), both should be equal.
        This method exists for future policy improvements to compare against.
        
        Key fix: Carry forward post-plan versions from one day to the next,
        and calculate each day's loss only from exposures still holding
        after that day's plan has been carried out (per R1.111).
        """
        baseline_loss = 0
        policy_loss = 0

        # Build initial current_versions from deployments (latest scans)
        current_versions: dict[tuple[str, str], Version] = {}
        for d in deployments:
            for pkg, ver in d.scanned_versions.items():
                current_versions[(d.deployment_id, pkg)] = ver

        # For baseline, we also need to track versions separately
        # (the baseline policy is the same as our policy, so both track same state)
        baseline_versions = dict(current_versions)

        # Map deployment_id -> deployment for quick lookup
        deployments_by_id = {d.deployment_id: d for d in deployments}
        advisories_by_id = {a.advisory_id: a for a in advisories}

        # Simulate each day
        for day in range(quarter_days):
            # Determine open exposures for this day based on CURRENT versions
            # (before this day's plan)
            # NOTE: Per R1.111, we must consider ALL open exposures on ALL days
            # (including non-window days) for loss calculation.
            # The plan only runs on window days, but loss is calculated every day.
            day_exposures_for_plan: list[Exposure] = []
            day_exposures_for_loss: list[Exposure] = []
            
            for exp in exposures:
                # Check if advisory is active on this day
                if exp.advisory.day > day:
                    continue
                deploy = deployments_by_id.get(exp.deployment_id)
                if deploy is None:
                    continue
                # Check if deployment runs this package
                if exp.package not in deploy.scanned_versions:
                    continue
                # Check if current version is exposed (using baseline_versions for baseline calc)
                base_ver = baseline_versions.get((exp.deployment_id, exp.package))
                if base_ver is None:
                    base_ver = deploy.scanned_versions.get(exp.package)
                if base_ver is None:
                    continue
                exposed = False
                for r in exp.advisory.ranges:
                    if r.contains(base_ver):
                        exposed = True
                        break
                if not exposed:
                    continue
                # This exposure is open on this day - add to loss list
                day_exposures_for_loss.append(exp)
                # Also add to plan list ONLY if day is in deployment's windows
                if (day % 7) in deploy.windows:
                    day_exposures_for_plan.append(exp)

            # Generate plan for this day using the baseline policy (only on window days)
            plan_input = PlanInput(
                day=day,
                slots=slots_per_day,
                deployments=deployments,
                advisories=advisories,
                releases=releases,
                exposures=day_exposures_for_plan,
            )

            upgrades = self.policy.select_upgrades(plan_input)

            # Apply upgrades to BOTH baseline_versions and current_versions
            # (since they are the same policy, they track the same state)
            for upg in upgrades:
                baseline_versions[(upg.deployment_id, upg.package)] = upg.version
                current_versions[(upg.deployment_id, upg.package)] = upg.version

            # Calculate BOTH baseline_loss and policy_loss for this day
            # AFTER the plan has been carried out
            # Per R1.111: "weights of the exposures that hold once that day's plan has been carried out"
            # This applies to ALL days, including non-window days
            for exp in day_exposures_for_loss:
                # Check if still exposed after plan (using updated versions)
                deploy_ver = current_versions.get((exp.deployment_id, exp.package))
                if deploy_ver is not None:
                    still_exposed = False
                    for r in exp.advisory.ranges:
                        if r.contains(deploy_ver):
                            still_exposed = True
                            break
                    if still_exposed:
                        # Both baseline and policy use the same post-plan state
                        # Use the deployment's criticality on the weighing day
                        deploy = deployments_by_id.get(exp.deployment_id)
                        dep_criticality = deploy.criticality if deploy else exp.criticality
                        weight = exp.weight_on_day(day, dep_criticality)
                        baseline_loss += weight
                        policy_loss += weight

        return baseline_loss, policy_loss

    def run_seeded_quarters(
        self,
        num_quarters: int = 10,
        **quarter_params
    ) -> list[QuarterResult]:
        """Run multiple seeded quarters and return results."""
        results: list[QuarterResult] = []
        for i in range(num_quarters):
            # Use different seed for each quarter
            quarter_seed = self.seed + i * 1000
            quarter_rng = random.Random(quarter_seed)

            # Temporarily replace RNG
            old_rng = self.rng
            self.rng = quarter_rng

            deployments, advisories, releases, exposures = self.generate_quarter(**quarter_params)

            baseline_loss, policy_loss = self.simulate_quarter(
                deployments, advisories, releases, exposures
            )

            result = QuarterResult(
                seed=quarter_seed,
                baseline_loss=baseline_loss,
                policy_loss=policy_loss,
                days=quarter_params.get('quarter_days', 90),
                deployments=len(deployments),
                advisories=len(advisories)
            )
            results.append(result)

            # Restore RNG
            self.rng = old_rng

        return results

    def print_results(self, results: list[QuarterResult]) -> None:
        """Print formatted results."""
        print(f"{'Seed':>10} | {'Baseline':>12} | {'Policy':>12} | {'Diff':>8} | {'Days':>4} | {'Deploys':>7} | {'Advisories':>10}")
        print("-" * 90)
        for r in results:
            diff = r.policy_loss - r.baseline_loss
            print(f"{r.seed:>10} | {r.baseline_loss:>12,} | {r.policy_loss:>12,} | {diff:>+8} | {r.days:>4} | {r.deployments:>7} | {r.advisories:>10}")

        if results:
            avg_baseline = sum(r.baseline_loss for r in results) / len(results)
            avg_policy = sum(r.policy_loss for r in results) / len(results)
            print("-" * 90)
            print(f"{'AVERAGE':>10} | {avg_baseline:>12,.0f} | {avg_policy:>12,.0f} | {avg_policy - avg_baseline:>+8.0f}")


def main():
    """Command-line entry point for measurement."""
    import argparse

    parser = argparse.ArgumentParser(description="Measure policy loss vs baseline")
    parser.add_argument("--quarters", type=int, default=10, help="Number of quarters to simulate")
    parser.add_argument("--seed", type=int, default=42, help="Base random seed")
    parser.add_argument("--deployments", type=int, default=300, help="Number of deployments")
    parser.add_argument("--advisories", type=int, default=600, help="Number of advisories")
    parser.add_argument("--days", type=int, default=90, help="Days per quarter")
    parser.add_argument("--slots", type=int, default=50, help="Slots per day")
    args = parser.parse_args()

    harness = MeasurementHarness(seed=args.seed)
    results = harness.run_seeded_quarters(
        num_quarters=args.quarters,
        num_deployments=args.deployments,
        num_advisories=args.advisories,
        quarter_days=args.days,
    )
    harness.print_results(results)


if __name__ == "__main__":
    main()