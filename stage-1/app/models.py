from pydantic import BaseModel, Field, field_validator, ConfigDict
from typing import Optional, List, Dict, Any
from enum import Enum
import json
import re


class Role(str, Enum):
    FEED = "feed"
    SCANNER = "scanner"
    TEAM = "team"
    OPS = "ops"


class TokenRecord(BaseModel):
    token: str
    role: Role
    team_id: Optional[str] = None
    day: int = 0


class Team(BaseModel):
    model_config = ConfigDict(extra='forbid')
    team_id: str
    token: str


class Deployment(BaseModel):
    model_config = ConfigDict(extra='forbid')
    deployment_id: str
    team_id: str
    criticality: int = Field(ge=1, le=5)
    windows: List[int] = Field(min_length=1)

    @field_validator("deployment_id")
    @classmethod
    def validate_deployment_id(cls, v):
        import re
        if not re.match(r'^[A-Za-z0-9_.:-]{1,64}$', v):
            raise ValueError("deployment_id format invalid")
        return v

    @field_validator("windows")
    @classmethod
    def validate_windows(cls, v):
        if len(set(v)) != len(v):
            raise ValueError("windows must be distinct")
        for w in v:
            if w < 0 or w > 6:
                raise ValueError("windows must be 0-6")
        return sorted(v)


class Release(BaseModel):
    model_config = ConfigDict(extra='forbid')
    package: str
    version: str
    day: int


class AdvisoryRange(BaseModel):
    model_config = ConfigDict(extra='forbid')
    introduced: Optional[str] = None
    fixed: Optional[str] = None


class Advisory(BaseModel):
    model_config = ConfigDict(extra='forbid', populate_by_name=True)
    advisory_id: str
    package: str
    ranges: List[AdvisoryRange] = Field(min_length=1, max_length=10)
    severity: int = Field(ge=0, le=100)
    likelihood: int = Field(ge=0, le=1000)
    published_day: int = Field(validation_alias='day', serialization_alias='published_day', ge=0)
    exploited_day: Optional[int] = Field(default=None, serialization_alias='exploited_day')
    exploited: bool = Field(default=False, exclude=True)

    @field_validator('published_day', mode='before')
    @classmethod
    def validate_day(cls, v):
        if not isinstance(v, int) or v < 0:
            raise ValueError("day must be >= 0")
        return v
    
    @field_validator('exploited_day', mode='before')
    @classmethod
    def validate_exploited_day(cls, v):
        if v is not None and (not isinstance(v, int) or v < 0):
            raise ValueError("exploited_day must be >= 0")
        return v


class ScanPackage(BaseModel):
    model_config = ConfigDict(extra='forbid')
    package: str
    version: str


class Scan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    packages: Dict[str, str]
    day: int


class DeploymentChange(BaseModel):
    model_config = ConfigDict(extra='forbid')
    deployment_id: str
    day: int
    criticality: Optional[int] = Field(default=None, ge=1, le=5)
    windows: Optional[List[int]] = None


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    day: int
    slots: int = Field(ge=0, le=1000)
    
    @field_validator('slots', 'day', mode='before')
    @classmethod
    def validate_int_type(cls, v):
        if type(v) is not int:
            raise ValueError("must be an integer")
        return v


class PlanUpgrade(BaseModel):
    model_config = ConfigDict(extra='forbid')
    deployment_id: str
    package: str
    version: str


class Plan(BaseModel):
    model_config = ConfigDict(extra='forbid')
    day: int
    slots: int
    upgrades: List[PlanUpgrade]


class Exposure(BaseModel):
    model_config = ConfigDict(extra='forbid')
    deployment_id: str
    advisory_id: str
    package: str
    fix_by: int
    opened_day: int
    exploited: bool = False


class Summary(BaseModel):
    model_config = ConfigDict(extra='forbid')
    day: int
    open_exposures: int
    overdue: int
    exploited_open: int
    risk: int


class ResetBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    teams: List[Team]
    deployments: List[Deployment]
    feed_token: str
    scanner_token: str
    ops_token: str


class NewTokenRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    token: str
    day: int
    role: Optional[Role] = None
    feed: Optional[bool] = None
    scanner: Optional[bool] = None
    team_id: Optional[str] = None

    @field_validator("role", "feed", "scanner", mode="before")
    @classmethod
    def check_exactly_one(cls, v, info):
        # We'll validate this in the endpoint
        return v


# Validation functions
VERSION_PATTERN = re.compile(r"^(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})$")
ID_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
PACKAGE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
IDEMPOTENCY_KEY_PATTERN = re.compile(r"^.{1,200}$")


def validate_version(version: str) -> tuple[bool, Optional[str]]:
    """Returns (is_valid, error_message)"""
    if not VERSION_PATTERN.match(version):
        return False, f"invalid version format: {version}"
    return True, None


def parse_version(version: str) -> tuple[int, int, int]:
    """Parse version string to tuple of ints for comparison."""
    parts = version.split(".")
    return (int(parts[0]), int(parts[1]), int(parts[2]))


def compare_versions(v1: str, v2: str) -> int:
    """Compare two versions. Returns -1 if v1 < v2, 0 if equal, 1 if v1 > v2."""
    p1 = parse_version(v1)
    p2 = parse_version(v2)
    if p1 < p2:
        return -1
    elif p1 > p2:
        return 1
    return 0


def version_in_range(version: str, introduced: Optional[str], fixed: Optional[str]) -> bool:
    """Check if version is in the range [introduced, fixed)."""
    if introduced is not None:
        if compare_versions(version, introduced) < 0:
            return False
    if fixed is not None:
        if compare_versions(version, fixed) >= 0:
            return False
    return True


def compute_fix_by(scan_day: int, windows: List[int]) -> int:
    """Compute the fix_by day: the next window day at or after scan_day."""
    for w in sorted(windows):
        # Find the next occurrence of this window day at or after scan_day
        days_ahead = (w - scan_day) % 7
        candidate = scan_day + days_ahead
        return candidate
    return scan_day  # fallback (should not happen as windows is non-empty)


def validate_id(id_str: str, field_name: str) -> tuple[bool, Optional[str]]:
    if not ID_PATTERN.match(id_str):
        return False, f"invalid {field_name} format"
    return True, None


def validate_package(name: str) -> tuple[bool, Optional[str]]:
    if not PACKAGE_PATTERN.match(name):
        return False, f"invalid package name format"
    return True, None


def validate_idempotency_key(key: str) -> tuple[bool, Optional[str]]:
    if not IDEMPOTENCY_KEY_PATTERN.match(key):
        return False, "invalid idempotency key"
    return True, None


class ErrorResponse(BaseModel):
    error: Dict[str, str] = Field(default_factory=dict)

    @classmethod
    def create(cls, code: str, message: str) -> "ErrorResponse":
        return cls(error={"code": code, "message": message})