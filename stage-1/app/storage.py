import json
import os
import threading
from typing import Any, Dict, List, Optional
from pathlib import Path

from .models import (
    Team, Deployment, Release, Advisory, Scan, DeploymentChange,
    Plan, Exposure, TokenRecord, Role, Summary,
    version_in_range, compare_versions, compute_fix_by
)


STATE_FILE = "./data/state.json"
STATE_DIR = "./data"


class Storage:
    def __init__(self):
        self._lock = threading.RLock()
        self._ensure_data_dir()
        self._load()

    def _ensure_data_dir(self):
        Path(STATE_DIR).mkdir(parents=True, exist_ok=True)

    def _load(self):
        with self._lock:
            if os.path.exists(STATE_FILE):
                try:
                    with open(STATE_FILE, "r") as f:
                        data = json.load(f)
                    self._deserialize(data)
                except (json.JSONDecodeError, KeyError):
                    self._init_empty()
            else:
                self._init_empty()

    def _init_empty(self):
        Path(STATE_DIR).mkdir(parents=True, exist_ok=True)
        self.teams: Dict[str, Team] = {}
        self.deployments: Dict[str, Deployment] = {}
        self.releases: Dict[str, Dict[str, Release]] = {}  # package -> version -> Release
        self.advisories: Dict[str, Advisory] = {}
        self.scans: Dict[str, Scan] = {}  # deployment_id -> latest Scan
        self.changes: List[DeploymentChange] = []
        self.plans: Dict[int, Plan] = {}  # day -> Plan
        self.exposures: Dict[str, Exposure] = {}  # key: deployment_id/advisory_id
        self.tokens: Dict[str, TokenRecord] = {}  # token -> TokenRecord
        self.token_to_caller: Dict[str, str] = {}  # token -> caller_id (for idempotency)
        self.idempotency_keys: Dict[str, Dict[str, Any]] = {}  # caller_id -> key -> response
        self.highest_day: int = 0
        self._save()

    def _deserialize(self, data: dict):
        self.teams = {t["team_id"]: Team(**t) for t in data.get("teams", [])}
        self.deployments = {d["deployment_id"]: Deployment(**d) for d in data.get("deployments", [])}
        self.releases = {}
        for pkg, versions in data.get("releases", {}).items():
            self.releases[pkg] = {v: Release(**rel) for v, rel in versions.items()}
        # advisories is serialized as dict keyed by advisory_id
        self.advisories = {aid: Advisory(**adv) for aid, adv in data.get("advisories", {}).items()}
        self.scans = {deployment_id: Scan(**scan_data) for deployment_id, scan_data in data.get("scans", {}).items()}
        self.changes = [DeploymentChange(**c) for c in data.get("changes", [])]
        self.plans = {int(day): Plan(**p) for day, p in data.get("plans", {}).items()}
        self.exposures = {k: Exposure(**e) for k, e in data.get("exposures", {}).items()}
        self.tokens = {t: TokenRecord(**tr) for t, tr in data.get("tokens", {}).items()}
        self.token_to_caller = data.get("token_to_caller", {})
        self.idempotency_keys = data.get("idempotency_keys", {})
        self.highest_day = data.get("highest_day", 0)

    def _serialize(self) -> dict:
        return {
            "teams": [t.model_dump() for t in self.teams.values()],
            "deployments": [d.model_dump() for d in self.deployments.values()],
            "releases": {
                pkg: {v: r.model_dump() for v, r in versions.items()}
                for pkg, versions in self.releases.items()
            },
            "advisories": {a: adv.model_dump() for a, adv in self.advisories.items()},
            "scans": {d: s.model_dump() for d, s in self.scans.items()},
            "changes": [c.model_dump() for c in self.changes],
            "plans": {str(day): p.model_dump() for day, p in self.plans.items()},
            "exposures": {k: e.model_dump() for k, e in self.exposures.items()},
            "tokens": {t: tr.model_dump() for t, tr in self.tokens.items()},
            "token_to_caller": self.token_to_caller,
            "idempotency_keys": self.idempotency_keys,
            "highest_day": self.highest_day,
        }

    def _save(self):
        with self._lock:
            tmp_file = STATE_FILE + ".tmp"
            with open(tmp_file, "w") as f:
                json.dump(self._serialize(), f)
            os.replace(tmp_file, STATE_FILE)

    # --- Token management ---
    def get_token_record(self, token: str) -> Optional[TokenRecord]:
        with self._lock:
            return self.tokens.get(token)

    def get_caller_id(self, token: str) -> Optional[str]:
        with self._lock:
            return self.token_to_caller.get(token)

    def add_token(self, token: str, role: Role, team_id: Optional[str], day: int) -> bool:
        with self._lock:
            if token in self.tokens:
                return False
            self.tokens[token] = TokenRecord(token=token, role=role, team_id=team_id, day=day)
            caller_id = f"{role.value}:{team_id}" if team_id else role.value
            self.token_to_caller[token] = caller_id
            self._save()
            return True

    def replace_token(self, old_token: str, new_token: str, role: Role, team_id: Optional[str], day: int) -> bool:
        with self._lock:
            if old_token not in self.tokens:
                return False
            if new_token in self.tokens:
                return False
            caller_id = self.token_to_caller.get(old_token)
            if not caller_id:
                return False
            # Remove old token
            del self.tokens[old_token]
            del self.token_to_caller[old_token]
            # Add new token
            self.tokens[new_token] = TokenRecord(token=new_token, role=role, team_id=team_id, day=day)
            self.token_to_caller[new_token] = caller_id
            self._save()
            return True

    # --- Idempotency ---
    def check_idempotency(self, caller_id: str, key: str, method: str = None, path: str = None, body: dict = None) -> Optional[Dict[str, Any]]:
        with self._lock:
            if caller_id not in self.idempotency_keys:
                return None
            entry = self.idempotency_keys[caller_id].get(key)
            if entry is None:
                return None
            # R1.115: idempotency key reuse across different bodies or paths returns 409
            # Check if the stored entry has method/path/body info and compare
            if method is not None and entry.get("method") != method:
                return "reuse"
            if path is not None and entry.get("path") != path:
                return "reuse"
            if body is not None and entry.get("body_request") != body:
                return "reuse"
            return entry

    def record_idempotency(self, caller_id: str, key: str, response: Dict[str, Any], status_code: int = 200, method: str = None, path: str = None, body: dict = None):
        with self._lock:
            if caller_id not in self.idempotency_keys:
                self.idempotency_keys[caller_id] = {}
            self.idempotency_keys[caller_id][key] = {
                "body": response, 
                "status_code": status_code,
                "method": method,
                "path": path,
                "body_request": body
            }
            self._save()

    # --- Teams ---
    def get_team(self, team_id: str) -> Optional[Team]:
        with self._lock:
            return self.teams.get(team_id)

    def add_team(self, team: Team):
        with self._lock:
            self.teams[team.team_id] = team
            self._save()

    # --- Deployments ---
    def get_deployment(self, deployment_id: str) -> Optional[Deployment]:
        with self._lock:
            return self.deployments.get(deployment_id)

    def get_deployments_by_team(self, team_id: str) -> List[Deployment]:
        with self._lock:
            return [d for d in self.deployments.values() if d.team_id == team_id]

    def add_deployment(self, deployment: Deployment):
        with self._lock:
            self.deployments[deployment.deployment_id] = deployment
            self._save()

    def update_deployment(self, deployment_id: str, criticality: Optional[int], windows: Optional[List[int]]) -> bool:
        with self._lock:
            if deployment_id not in self.deployments:
                return False
            d = self.deployments[deployment_id]
            if criticality is not None:
                d.criticality = criticality
            if windows is not None:
                d.windows = windows
            self._save()
            return True

    # --- Releases ---
    def get_release(self, package: str, version: str) -> Optional[Release]:
        with self._lock:
            return self.releases.get(package, {}).get(version)

    def get_releases_for_package(self, package: str) -> List[Release]:
        with self._lock:
            return list(self.releases.get(package, {}).values())

    def get_all_releases(self) -> List[Release]:
        with self._lock:
            result = []
            for versions in self.releases.values():
                result.extend(versions.values())
            return result

    def add_release(self, release: Release):
        with self._lock:
            if release.package not in self.releases:
                self.releases[release.package] = {}
            self.releases[release.package][release.version] = release
            self._save()

    # --- Advisories ---
    def get_advisory(self, advisory_id: str) -> Optional[Advisory]:
        with self._lock:
            return self.advisories.get(advisory_id)

    def get_advisories_for_package(self, package: str) -> List[Advisory]:
        with self._lock:
            return [a for a in self.advisories.values() if a.package == package]

    def get_all_advisories(self) -> List[Advisory]:
        with self._lock:
            return list(self.advisories.values())

    def add_advisory(self, advisory: Advisory):
        with self._lock:
            self.advisories[advisory.advisory_id] = advisory
            self._save()

    def mark_advisory_exploited(self, advisory_id: str, day: int) -> Optional[bool]:
        """Returns True if newly exploited, False if already exploited, None if not found."""
        with self._lock:
            if advisory_id not in self.advisories:
                return None
            adv = self.advisories[advisory_id]
            if adv.exploited:
                return False
            adv.exploited = True
            adv.exploited_day = day
            self._save()
            return True

    # --- Scans ---
    def get_scan(self, deployment_id: str) -> Optional[Scan]:
        with self._lock:
            return self.scans.get(deployment_id)

    def add_scan(self, deployment_id: str, scan: Scan):
        with self._lock:
            self.scans[deployment_id] = scan
            self._recompute_exposures_for_deployment(deployment_id)
            self._save()

    # --- Changes ---
    def add_change(self, change: DeploymentChange):
        with self._lock:
            self.changes.append(change)
            # Apply the change to deployment
            if change.deployment_id in self.deployments:
                d = self.deployments[change.deployment_id]
                if change.criticality is not None:
                    d.criticality = change.criticality
                if change.windows is not None:
                    d.windows = change.windows
                self._recompute_exposures_for_deployment(change.deployment_id)
            self._save()

    def apply_change(self, deployment_id: str, change: DeploymentChange):
        """Apply a deployment change from the API (which doesn't include deployment_id in body)."""
        with self._lock:
            if deployment_id not in self.deployments:
                raise ValueError("deployment not found")
            d = self.deployments[deployment_id]
            if change.criticality is not None:
                d.criticality = change.criticality
            if change.windows is not None:
                d.windows = change.windows
            # Store the change with deployment_id for history
            from .models import DeploymentChange as DCModel
            self.changes.append(DCModel(deployment_id=deployment_id, day=change.day, criticality=change.criticality, windows=change.windows))
            self._recompute_exposures_for_deployment(deployment_id)
            self._save()

    # --- Plans ---
    def get_plan(self, day: int) -> Optional[Plan]:
        with self._lock:
            return self.plans.get(day)

    def add_plan(self, plan: Plan):
        with self._lock:
            self.plans[plan.day] = plan
            self._save()

    # --- Exposures ---
    def get_exposure(self, deployment_id: str, advisory_id: str) -> Optional[Exposure]:
        with self._lock:
            return self.exposures.get(f"{deployment_id}/{advisory_id}")

    def get_exposures_for_deployment(self, deployment_id: str) -> List[Exposure]:
        with self._lock:
            return [e for k, e in self.exposures.items() if k.startswith(f"{deployment_id}/")]

    def get_exposures_for_team(self, team_id: str) -> List[Exposure]:
        with self._lock:
            team_deployment_ids = {d.deployment_id for d in self.deployments.values() if d.team_id == team_id}
            return [e for k, e in self.exposures.items() if k.split("/")[0] in team_deployment_ids]

    def get_all_exposures(self) -> List[Exposure]:
        with self._lock:
            return list(self.exposures.values())

    def _recompute_exposures_for_deployment(self, deployment_id: str):
        """Recompute exposures for a deployment based on latest scan."""
        scan = self.scans.get(deployment_id)
        if not scan:
            # Remove all exposures for this deployment
            to_remove = [k for k in self.exposures if k.startswith(f"{deployment_id}/")]
            for k in to_remove:
                del self.exposures[k]
            return

        deployment = self.deployments.get(deployment_id)
        if not deployment:
            return

        # Get all advisories for packages this deployment runs
        current_exposure_keys = set()
        for package, version in scan.packages.items():
            advisories = self.get_advisories_for_package(package)
            for adv in advisories:
                for adv_range in adv.ranges:
                    if version_in_range(version, adv_range.introduced, adv_range.fixed):
                        # Exposure exists
                        key = f"{deployment_id}/{adv.advisory_id}"
                        current_exposure_keys.add(key)
                        if key not in self.exposures:
                            # New exposure - fix_by is the plan day that would close it
                            # The fix_by day is set when exposure opens and never changes
                            # For now, we need to compute fix_by based on when a plan could close it
                            # Actually, the fix_by is the day the exposure opens (day of scan) + ... 
                            # Let me re-read the spec: "An exposure's fix-by day is set when the exposure opens and never changes."
                            # The fix_by is the day the exposure opens (the scan day) plus some calculation?
                            # Actually, looking at the weight formula: "5 if d > fix_by else 1" - fix_by seems to be a deadline day
                            # The fix_by is set when exposure opens. For now, let's set it to the day the scan was reported
                            # Wait, the plan's day is when the upgrade happens. The fix_by should be the latest day a plan could run to close it.
                            # Actually, from the policy: the plan runs on a specific day, and upgrades are applied that day.
                            # The exposure opens on the scan day. The fix_by is... the day by which a fix must be applied.
                            # I'll set fix_by to the scan day for now, but this might need adjustment.
                            # Exposure opens on the later of scan day and advisory publication day
                            opened_day = max(scan.day, adv.published_day)
                            fix_by = compute_fix_by(adv.severity, opened_day)
                            self.exposures[key] = Exposure(
                                deployment_id=deployment_id,
                                advisory_id=adv.advisory_id,
                                package=package,
                                version=version,
                                fix_by=fix_by,
                                opened_day=opened_day,
                                exploited=adv.exploited,
                                overdue=False
                            )
                        else:
                            # Update exploited status
                            self.exposures[key].exploited = adv.exploited
                        break  # Only need one range to match

        # Remove exposures that no longer apply
        to_remove = [k for k in self.exposures if k.startswith(f"{deployment_id}/") and k not in current_exposure_keys]
        for k in to_remove:
            del self.exposures[k]

    def recompute_all_exposures(self):
        with self._lock:
            self.exposures.clear()
            for deployment_id in self.scans:
                self._recompute_exposures_for_deployment(deployment_id)
            self._save()

    # --- Highest day ---
    def get_highest_day(self) -> int:
        with self._lock:
            return self.highest_day

    def set_highest_day(self, day: int):
        with self._lock:
            if day > self.highest_day:
                self.highest_day = day
                self._save()

    # --- State transfer ---
    def export_state(self) -> dict:
        with self._lock:
            return self._serialize()

    def import_state(self, data: dict):
        with self._lock:
            self._deserialize(data)
            self._save()

    # --- Summary ---
    def compute_summary(self) -> Summary:
        with self._lock:
            day = self.highest_day
            open_exposures = list(self.exposures.values())
            open_count = len(open_exposures)
            overdue = sum(1 for e in open_exposures if day > e.fix_by)
            exploited_open = sum(1 for e in open_exposures if e.exploited)
            
            # Compute risk
            risk = 0
            for e in open_exposures:
                adv = self.advisories.get(e.advisory_id)
                if not adv:
                    continue
                dep = self.deployments.get(e.deployment_id)
                if not dep:
                    continue
                criticality = dep.criticality
                severity = adv.severity
                exploited_factor = 10 if adv.exploited and adv.exploited_day is not None and adv.exploited_day <= day else 1
                overdue_factor = 5 if day > e.fix_by else 1
                weight = criticality * severity * exploited_factor * overdue_factor
                risk += weight

            return Summary(
                day=day,
                open_exposures=open_count,
                overdue=overdue,
                exploited_open=exploited_open,
                risk=risk
            )


# Global storage instance
storage = Storage()