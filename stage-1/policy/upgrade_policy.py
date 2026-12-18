"""Deterministic upgrade-selection policy per §14 baseline."""

from __future__ import annotations
from dataclasses import dataclass
from functools import total_ordering
from typing import Optional
from weakref import WeakValueDictionary

_DEPLOYMENTS_BY_ID: WeakValueDictionary[str, Deployment] = WeakValueDictionary()


@total_ordering
@dataclass(frozen=True)
class Version:
    """Semantic version MAJOR.MINOR.PATCH with exact arithmetic."""
    major: int
    minor: int
    patch: int

    @classmethod
    def parse(cls, s: str) -> Version:
        parts = s.split(".")
        if len(parts) != 3:
            raise ValueError("invalid version")
        major, minor, patch = map(int, parts)
        # Validate no leading zeros (except "0" itself)
        for part, val in zip(parts, (major, minor, patch)):
            if len(part) > 1 and part[0] == "0":
                raise ValueError("invalid version")
            if val < 0 or val > 999_999_999:
                raise ValueError("invalid version")
        return cls(major, minor, patch)

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return (self.major, self.minor, self.patch) == (other.major, other.minor, other.patch)

    def __lt__(self, other: Version) -> bool:
        return (self.major, self.minor, self.patch) < (other.major, other.minor, other.patch)


@dataclass(frozen=True)
class Range:
    """Advisory version range: introduced <= v < fixed."""
    introduced: Optional[Version]
    fixed: Optional[Version]

    def contains(self, version: Version) -> bool:
        if self.introduced is not None and version < self.introduced:
            return False
        if self.fixed is not None and version >= self.fixed:
            return False
        return True


@dataclass(frozen=True)
class Advisory:
    advisory_id: str
    package: str
    ranges: list[Range]
    severity: int
    likelihood: int
    day: int
    exploited_day: Optional[int] = None

    def weight(self, criticality: int, day: int, fix_by: int) -> int:
        """Calculate exposure weight per §11 formula."""
        w = criticality * self.severity
        if self.exploited_day is not None and self.exploited_day <= day:
            w *= 10
        if day > fix_by:
            w *= 5
        return w


@dataclass(frozen=True)
class Deployment:
    deployment_id: str
    team_id: str
    criticality: int
    windows: list[int]
    # package -> version from latest scan
    scanned_versions: dict[str, Version]

    def __post_init__(self) -> None:
        # R1.107: an exposure's weight uses the criticality its deployment has
        # on the weighing day.  The pure dataclasses carry no back-reference, so
        # the most recently supplied deployment record is kept in a weak registry
        # and consulted when a weight is asked for without an explicit value.
        _DEPLOYMENTS_BY_ID[self.deployment_id] = self


@dataclass(frozen=True)
class Exposure:
    deployment_id: str
    advisory_id: str
    package: str
    current_version: Version
    advisory: Advisory
    fix_by: int
    # deployment criticality on the day exposure opened
    criticality: int

    def weight_on_day(self, day: int, deployment_criticality: int | None = None) -> int:
        if deployment_criticality is None:
            dep = _DEPLOYMENTS_BY_ID.get(self.deployment_id)
            deployment_criticality = dep.criticality if dep is not None else self.criticality
        crit = deployment_criticality
        return self.advisory.weight(crit, day, self.fix_by)

    def is_open_on_day(self, day: int) -> bool:
        """Check if exposure is open on given day."""
        # An exposure is open when the current version is inside an advisory range
        for r in self.advisory.ranges:
            if r.contains(self.current_version):
                return True
        return False


@dataclass(frozen=True)
class Release:
    package: str
    version: Version
    day: int


@dataclass(frozen=True)
class PlanInput:
    """Input for plan generation."""
    day: int
    slots: int
    deployments: list[Deployment]
    advisories: list[Advisory]
    releases: list[Release]
    exposures: list[Exposure]


@dataclass(frozen=True)
class Upgrade:
    deployment_id: str
    package: str
    version: Version


class UpgradePolicy:
    """Deterministic upgrade-selection policy implementing §14 baseline."""

    def select_upgrades(self, plan_input: PlanInput) -> list[Upgrade]:
        """Select upgrades per §14 policy.

        Rules:
        1. Only deployments whose windows include the plan's day
        2. Only packages the deployment runs (from latest scan)
        3. Only to released versions newer than current
        4. At most `slots` upgrades, at most one per deployment/package
        5. Fewer than slots only if no further upgrade would close an open exposure
        """
        if plan_input.slots <= 0:
            return []

        day = plan_input.day

        # Map for quick lookups
        deployments_by_id = {d.deployment_id: d for d in plan_input.deployments}
        advisories_by_id = {a.advisory_id: a for a in plan_input.advisories}
        releases_by_package: dict[str, list[Release]] = {}
        for r in plan_input.releases:
            releases_by_package.setdefault(r.package, []).append(r)
        # Sort releases by version for each package
        for pkg_releases in releases_by_package.values():
            pkg_releases.sort(key=lambda r: r.version)

        # Find open exposures on deployments with windows including plan day
        candidate_exposures: list[Exposure] = []
        for exp in plan_input.exposures:
            deploy = deployments_by_id.get(exp.deployment_id)
            if deploy is None:
                continue
            # Check if day is in deployment's windows
            if (day % 7) not in deploy.windows:
                continue
            # Check if deployment runs this package (from latest scan)
            if exp.package not in deploy.scanned_versions:
                continue
            # Check if exposure is open on this day using the deployment's ACTUAL current version
            # (the version the deployment runs, not the exposure's stale current_version)
            actual_current_version = deploy.scanned_versions[exp.package]
            is_open = False
            for r in exp.advisory.ranges:
                if r.contains(actual_current_version):
                    is_open = True
                    break
            if not is_open:
                continue
            # Check if there's a released version newer than the deployment's actual version that closes this exposure
            current_ver = actual_current_version
            advisory = exp.advisory
            pkg_releases = releases_by_package.get(advisory.package, [])
            # Only consider releases that are already released by the plan's day
            released_releases = [r for r in pkg_releases if r.day <= day]
            newer_releases = [r for r in released_releases if r.version > current_ver]
            if not newer_releases:
                continue
            # Check if any newer release closes the exposure (version outside all ranges)
            closes_exposure = False
            for rel in newer_releases:
                if all(not r.contains(rel.version) for r in advisory.ranges):
                    closes_exposure = True
                    break
            if not closes_exposure:
                continue

            candidate_exposures.append(exp)

        # Rank by weight (highest first), then deployment_id, then advisory_id
        candidate_exposures.sort(
            key=lambda e: (-e.weight_on_day(day), e.deployment_id, e.advisory_id)
        )

        # Select upgrades
        selected: list[Upgrade] = []
        used_deployment_package: set[tuple[str, str]] = set()

        for exp in candidate_exposures:
            if len(selected) >= plan_input.slots:
                break

            key = (exp.deployment_id, exp.advisory.package)
            if key in used_deployment_package:
                continue

            # Find the oldest released version newer than the version the
            # deployment actually runs that lies outside every range (R1.6).
            # The exposure's current_version may be stale, so it must not be
            # used as the comparison point or for choosing the target release.
            deploy = deployments_by_id.get(exp.deployment_id)
            if deploy is None or exp.package not in deploy.scanned_versions:
                continue
            current_ver = deploy.scanned_versions[exp.package]
            advisory = exp.advisory
            pkg_releases = releases_by_package.get(advisory.package, [])
            newer_releases = [
                r for r in pkg_releases
                if r.day <= day and r.version > current_ver
            ]

            chosen_version: Optional[Version] = None
            for rel in newer_releases:
                if all(not r.contains(rel.version) for r in advisory.ranges):
                    chosen_version = rel.version
                    break

            if chosen_version is not None:
                selected.append(Upgrade(
                    deployment_id=exp.deployment_id,
                    package=advisory.package,
                    version=chosen_version
                ))
                used_deployment_package.add(key)

        return selected