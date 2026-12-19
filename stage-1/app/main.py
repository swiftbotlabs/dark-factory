from fastapi import FastAPI, Request, Header, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from typing import Optional, List, Dict, Any
import json

from .models import (
    Team, Deployment, Release, Advisory, AdvisoryRange, Scan, DeploymentChange,
    PlanRequest, Plan, PlanUpgrade, Exposure, Summary, ResetBody, NewTokenRequest,
    Role, ErrorResponse, validate_version, validate_id, validate_package,
    validate_idempotency_key, compare_versions, version_in_range
)
from .storage import storage

app = FastAPI()


# --- Error handling ---
@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "validation_failed", "message": "validation failed"}}
    )

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if exc.status_code == 422:
        # exc.detail could be a dict (our format) or a string
        if isinstance(exc.detail, dict):
            code = exc.detail.get("code", "validation_failed")
            message = exc.detail.get("message", "validation failed")
        else:
            code = "validation_failed"
            message = str(exc.detail)
    else:
        # For other status codes, exc.detail should be a dict with code and message
        if isinstance(exc.detail, dict):
            code = exc.detail.get("code", "error")
            message = exc.detail.get("message", str(exc.detail))
        else:
            code = "error"
            message = str(exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": code, "message": message}}
    )

import starlette.exceptions

# NOTE: Do NOT add a separate starlette.exceptions.HTTPException handler.
# FastAPI's HTTPException inherits from starlette's, so the handler above
# catches both. Adding both causes double-handling and
# "Response content longer than Content-Length" errors.

@app.exception_handler(starlette.exceptions.HTTPException)
async def starlette_http_exception_handler(request: Request, exc: starlette.exceptions.HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": "error", "message": str(exc.detail)}}
    )

@app.exception_handler(ValidationError)
async def validation_exception_handler(request: Request, exc: ValidationError):
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "validation_failed", "message": "validation failed"}}
    )


# --- Middleware for request validation order ---
async def validate_request(
    request: Request,
    required_role: Optional[List[Role]] = None,
    path_ids: Optional[Dict[str, str]] = None,
    check_existence: Optional[Dict[str, callable]] = None,
):
    """
    Validates request in order (steps 1-3):
    1. Token
    2. Permission (role)
    3. Path IDs (format AND existence)
    Returns (caller_id, token_record) for later steps
    """
    # 1. Token (except health and _test endpoints)
    if not (request.url.path == "/health" or request.url.path.startswith("/_test/")):
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "missing or invalid token"})
        token = auth_header[7:]
        token_record = storage.get_token_record(token)
        if not token_record:
            raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "unknown token"})
        
        # 2. Permission
        if required_role and token_record.role not in required_role:
            raise HTTPException(status_code=403, detail={"code": "forbidden", "message": "token not allowed for this operation"})
        
        caller_id = storage.get_caller_id(token)
        if not caller_id:
            raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "token caller not found"})
    else:
        token = None
        token_record = None
        caller_id = "test"

    # 3. Path IDs (format AND existence validation)
    if path_ids:
        for param_name, param_value in path_ids.items():
            # Format validation
            valid, err = validate_id(param_value, param_name)
            if not valid:
                raise HTTPException(status_code=404, detail={"code": "not_found", "message": f"{param_name} not found"})
            
            # Existence validation
            if check_existence and param_name in check_existence:
                getter = check_existence[param_name]
                if not getter(param_value):
                    raise HTTPException(status_code=404, detail={"code": "not_found", "message": f"{param_name} not found"})

    return caller_id, token_record


async def validate_idempotency_and_stale(request: Request, caller_id: str, body_day: int, require_idempotency: bool = True):
    """
    Validates request in order (steps 5-6):
    5. Idempotency key
    6. Stale time
    Returns cached response if idempotency key was seen before, None otherwise
    """
    # 5. Idempotency key
    if require_idempotency:
        idempotency_key = request.headers.get("Idempotency-Key")
        if not idempotency_key:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "missing idempotency key"})
        valid, err = validate_idempotency_key(idempotency_key)
        if not valid:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
        
        # Get request body for idempotency comparison
        body_dict = await request.json()
        
        # Check for repeat (before stale_time per R1.116)
        cached = storage.check_idempotency(caller_id, idempotency_key, request.method, request.url.path, body_dict)
        if cached == "reuse":
            raise HTTPException(status_code=409, detail={"code": "idempotency_key_reuse", "message": "idempotency key reused with different request"})
        if cached is not None:
            # Return cached response with original status code
            return JSONResponse(status_code=cached["status_code"], content=cached["body"])
        
        # Store key for later recording (we'll record after successful processing)
        request.state.idempotency_key = idempotency_key
        request.state.caller_id = caller_id
        request.state.idempotency_body = body_dict

    # 6. Stale time check - only for state-changing requests
    highest_day = storage.get_highest_day()
    if body_day < highest_day:
        raise HTTPException(status_code=409, detail={"code": "stale_time", "message": "request day is stale"})

    return None


# --- Endpoints ---

@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/_test/reset")
async def reset(request: Request, body: ResetBody):
    # Validate body - check for extra fields
    body_dict = await request.json()
    allowed_fields = {"teams", "deployments", "feed_token", "scanner_token", "ops_token"}
    if set(body_dict.keys()) != allowed_fields:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "invalid reset body"})
    
    # Validate tokens are unique
    tokens = [body.feed_token, body.scanner_token, body.ops_token]
    if len(set(tokens)) != 3 or any(not t for t in tokens):
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "tokens must be unique and non-empty"})
    
    # Validate team_ids in deployments match teams
    team_ids = {t.team_id for t in body.teams}
    for dep in body.deployments:
        if dep.team_id not in team_ids:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "deployment references unknown team"})
    
    # Validate team tokens are unique
    team_tokens = [t.token for t in body.teams]
    if len(set(team_tokens)) != len(team_tokens):
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "team tokens must be unique"})
    
    # All validation passed - perform reset
    storage._init_empty()
    
    # Add teams and their tokens
    for team in body.teams:
        storage.add_team(team)
        storage.add_token(team.token, Role.TEAM, team.team_id, 0)
    
    # Add deployments
    for dep in body.deployments:
        storage.add_deployment(dep)
    
    # Add role tokens
    storage.add_token(body.feed_token, Role.FEED, None, 0)
    storage.add_token(body.scanner_token, Role.SCANNER, None, 0)
    storage.add_token(body.ops_token, Role.OPS, None, 0)
    
    return Response(status_code=204)


@app.get("/_test/export")
async def export():
    return storage.export_state()


@app.post("/_test/import")
async def import_state(request: Request):
    body = await request.json()
    try:
        # Validate this is a document we produced by checking required structure
        required_keys = {"teams", "deployments", "releases", "advisories", "scans", "changes", "plans", "exposures", "tokens", "token_to_caller", "idempotency_keys", "highest_day"}
        if not isinstance(body, dict) or not required_keys.issubset(body.keys()):
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "invalid import document"})
        storage.import_state(body)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "invalid import document"})
    return JSONResponse(status_code=204, content=None)


@app.post("/tokens")
async def create_token(request: Request):
    # 1-3: Token, permission, path IDs (no path IDs for this endpoint)
    result = await validate_request(request, required_role=[Role.OPS])
    caller_id, token_record = result
    
    # 4. Body validation - parse manually to enforce check order
    body_dict = await request.json()
    
    # Check for extra fields
    allowed_fields = {"token", "day", "role", "feed", "scanner", "team_id"}
    if not set(body_dict.keys()).issubset(allowed_fields):
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "invalid token body"})
    
    # Validate required fields
    token = body_dict.get("token")
    body_day = body_dict.get("day")
    role = body_dict.get("role")
    feed = body_dict.get("feed")
    scanner = body_dict.get("scanner")
    team_id = body_dict.get("team_id")
    
    if not isinstance(token, str) or not token:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "token required"})
    if not isinstance(body_day, int) or body_day < 0:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "day must be >= 0"})
    
    # Validate exactly one of role, feed, scanner, team_id
    selectors = sum(1 for x in [role, feed, scanner, team_id] if x)
    if selectors != 1:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "exactly one of role, feed, scanner, team_id required"})
    
    # 5. Idempotency key
    idempotency_key = request.headers.get("Idempotency-Key")
    if not idempotency_key:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "missing idempotency key"})
    valid, err = validate_idempotency_key(idempotency_key)
    if not valid:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    
    # Check for repeat
    cached = storage.check_idempotency(caller_id, idempotency_key)
    if cached is not None:
        return JSONResponse(status_code=cached["status_code"], content=cached["body"])
    
    # 6. Stale time
    highest_day = storage.get_highest_day()
    if body_day < highest_day:
        raise HTTPException(status_code=409, detail={"code": "stale_time", "message": "request day is stale"})
    
    # 7. State checks
    if team_id:
        team = storage.get_team(team_id)
        if not team:
            raise HTTPException(status_code=404, detail={"code": "not_found", "message": "team not found"})
    
    # Validate token not taken
    if token in storage.tokens:
        raise HTTPException(status_code=409, detail={"code": "token_taken", "message": "token already taken"})
    
    # Determine role - only 'role' field with "feed" or "scanner" values, or 'team_id' field
    if role is not None:
        if not isinstance(role, str) or role not in ["feed", "scanner"]:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "invalid role"})
        role_enum = Role(role)
    elif team_id is not None:
        role_enum = Role.TEAM
    elif feed is not None or scanner is not None:
        # Old boolean fields - reject per R1.57 (DECISIONS.md D1)
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "boolean feed/scanner not allowed"})
    else:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "exactly one of role (feed or scanner) or team_id required"})
    
    # Validate role is not ops (ops cannot be assigned to other callers)
    if role_enum == Role.OPS:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "cannot create ops token"})
    
    # Replace token
    if team_id:
        old_token = storage.get_team(team_id).token
        if not storage.replace_token(old_token, token, role_enum, team_id, body_day):
            raise HTTPException(status_code=409, detail={"code": "token_taken", "message": "token replacement failed"})
        
        # Update team token
        team = storage.get_team(team_id)
        team.token = token
        storage._save()
    else:
        # For feed/scanner, just add new token
        storage.add_token(token, role_enum, None, body_day)
    
    if team_id:
        response_content = {"token": {"team_id": team_id, "day": body_day}}
    else:
        response_content = {"token": {"role": role_enum.value, "day": body_day}}
    
    # Record idempotency
    storage.record_idempotency(caller_id, idempotency_key, response_content)
    
    return response_content


@app.post("/releases")
async def create_release(request: Request):
    # 1-3: Token, permission, path IDs (no path IDs for this endpoint)
    result = await validate_request(request, required_role=[Role.FEED])
    caller_id, token_record = result
    
    # 4. Body validation - parse manually to enforce check order
    body_dict = await request.json()
    
    # Check for extra fields
    allowed_fields = {"package", "version", "day"}
    if set(body_dict.keys()) != allowed_fields:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "invalid release body"})
    
    package = body_dict.get("package")
    version = body_dict.get("version")
    body_day = body_dict.get("day")
    
    if not isinstance(package, str):
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "package required"})
    if not isinstance(version, str):
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "version required"})
    if not isinstance(body_day, int) or body_day < 0:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "day must be >= 0"})
    
    valid, err = validate_package(package)
    if not valid:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    valid, err = validate_version(version)
    if not valid:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    
    # 5. Idempotency key
    idempotency_key = request.headers.get("Idempotency-Key")
    if not idempotency_key:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "missing idempotency key"})
    valid, err = validate_idempotency_key(idempotency_key)
    if not valid:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    
    # Check for repeat
    print("DEBUG: checking cached idempotency")
    cached = storage.check_idempotency(caller_id, idempotency_key, request.method, request.url.path, body_dict)
    print(f"DEBUG: cached = {cached}")
    if cached == "reuse":
        raise HTTPException(status_code=409, detail={"code": "idempotency_key_reuse", "message": "idempotency key reused with different request"})
    if cached is not None:
        return JSONResponse(status_code=cached["status_code"], content=cached["body"])
    
    # 6. Stale time
    print("DEBUG: checking stale time")
    highest_day = storage.get_highest_day()
    print(f"DEBUG: highest_day = {highest_day}, body_day = {body_day}")
    if body_day < highest_day:
        print("DEBUG: stale time")
        raise HTTPException(status_code=409, detail={"code": "stale_time", "message": "request day is stale"})
    
    # 7. State checks
    if storage.get_release(package, version):
        raise HTTPException(status_code=409, detail={"code": "already_released", "message": "release already exists"})
    
    # Update highest day
    storage.set_highest_day(body_day)
    
    release = Release(package=package, version=version, day=body_day)
    storage.add_release(release)
    
    response_content = {"release": release.model_dump()}
    
    # Record idempotency with status code 201
    storage.record_idempotency(caller_id, idempotency_key, response_content, 201)
    
    return JSONResponse(status_code=201, content=response_content)


@app.post("/advisories")
async def create_advisory(request: Request, body: Advisory):
    # 1-3: Token, permission, path IDs (no path IDs for this endpoint)
    result = await validate_request(request, required_role=[Role.FEED])
    caller_id, token_record = result
    
    # 4. Body validation (Pydantic already validated model, check extra fields)
    valid, err = validate_id(body.advisory_id, "advisory_id")
    if not valid:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    valid, err = validate_package(body.package)
    if not valid:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    if len(body.ranges) < 1 or len(body.ranges) > 10:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "ranges must have 1-10 entries"})
    for r in body.ranges:
        if r.introduced:
            valid, err = validate_version(r.introduced)
            if not valid:
                raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
        if r.fixed:
            valid, err = validate_version(r.fixed)
            if not valid:
                raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
        if r.introduced and r.fixed:
            if compare_versions(r.introduced, r.fixed) >= 0:
                raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "introduced must be older than fixed"})
    if body.severity < 0 or body.severity > 100:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "severity must be 0-100"})
    if body.likelihood < 0 or body.likelihood > 1000:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "likelihood must be 0-1000"})
    if body.published_day < 0:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "day must be >= 0"})
    
    # 5. Idempotency key
    idempotency_key = request.headers.get("Idempotency-Key")
    if not idempotency_key:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "missing idempotency key"})
    valid, err = validate_idempotency_key(idempotency_key)
    if not valid:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    
    # Check for repeat
    cached = storage.check_idempotency(caller_id, idempotency_key)
    if cached is not None:
        return JSONResponse(status_code=cached["status_code"], content=cached["body"])
    
    # 6. Stale time
    body_day = body.published_day
    highest_day = storage.get_highest_day()
    if body_day < highest_day:
        raise HTTPException(status_code=409, detail={"code": "stale_time", "message": "request day is stale"})
    
    # 7. State checks
    # Check already exists
    if storage.get_advisory(body.advisory_id):
        raise HTTPException(status_code=409, detail={"code": "already_exists", "message": "advisory already exists"})
    
    # Update highest day
    storage.set_highest_day(body_day)
    
    advisory = Advisory(
        advisory_id=body.advisory_id,
        package=body.package,
        ranges=body.ranges,
        severity=body.severity,
        likelihood=body.likelihood,
        published_day=body_day
    )
    storage.add_advisory(advisory)
    
    # Recompute exposures for all deployments that have scans
    storage.recompute_all_exposures()
    
    response_content = {"advisory": advisory.model_dump(by_alias=True)}
    
    # Record idempotency
    storage.record_idempotency(caller_id, idempotency_key, response_content)
    
    return JSONResponse(status_code=201, content=response_content)


@app.post("/advisories/{advisory_id}/exploited")
async def mark_exploited(advisory_id: str, request: Request, body: dict):
    # 1-3: Token, permission, path IDs
    result = await validate_request(request, required_role=[Role.FEED], path_ids={"advisory_id": advisory_id})
    caller_id, token_record = result
    
    # 4. Body validation
    if "day" not in body:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "day required"})
    day = body["day"]
    if not isinstance(day, int) or day < 0:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "day must be integer >= 0"})
    
    # 5. Idempotency key
    idempotency_key = request.headers.get("Idempotency-Key")
    if not idempotency_key:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "missing idempotency key"})
    valid, err = validate_idempotency_key(idempotency_key)
    if not valid:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    
    # Check for repeat
    cached = storage.check_idempotency(caller_id, idempotency_key)
    if cached is not None:
        return JSONResponse(status_code=cached["status_code"], content=cached["body"])
    
    # 6. Stale time
    body_day = day
    highest_day = storage.get_highest_day()
    if body_day < highest_day:
        raise HTTPException(status_code=409, detail={"code": "stale_time", "message": "request day is stale"})
    
    # 7. State checks
    # Check advisory exists
    if not storage.get_advisory(advisory_id):
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "advisory not found"})
    
    # Update highest day
    storage.set_highest_day(body_day)
    
    result = storage.mark_advisory_exploited(advisory_id, day)
    if result is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "advisory not found"})
    if result is False:
        raise HTTPException(status_code=409, detail={"code": "already_exploited", "message": "advisory already exploited"})
    
    # Recompute exposures
    storage.recompute_all_exposures()
    
    # Return the updated advisory
    advisory = storage.get_advisory(advisory_id)
    response_content = {"advisory": advisory.model_dump()}
    
    # Record idempotency
    storage.record_idempotency(caller_id, idempotency_key, response_content)
    
    return JSONResponse(status_code=200, content=response_content)


@app.post("/deployments/{deployment_id}/scans")
async def report_scan(deployment_id: str, request: Request):
    # 1-3: Token, permission, path IDs
    result = await validate_request(
        request, 
        required_role=[Role.SCANNER], 
        path_ids={"deployment_id": deployment_id},
        check_existence={"deployment_id": storage.get_deployment}
    )
    caller_id, token_record = result
    
    # 4. Body validation - parse manually to enforce check order
    body_dict = await request.json()
    
    # Check for extra fields
    allowed_fields = {"day", "packages"}
    if set(body_dict.keys()) != allowed_fields:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "invalid scan body"})
    
    # Validate day
    body_day = body_dict.get("day")
    if not isinstance(body_day, int) or body_day < 0:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "day must be >= 0"})
    
    # Validate packages
    packages = body_dict.get("packages")
    if not isinstance(packages, list):
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "packages must be a list"})
    
    seen_packages = set()
    for pkg_item in packages:
        if not isinstance(pkg_item, dict):
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "package must be an object"})
        pkg_allowed = {"package", "version"}
        if set(pkg_item.keys()) != pkg_allowed:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "package object has invalid fields"})
        
        package = pkg_item.get("package")
        version = pkg_item.get("version")
        
        if package in seen_packages:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "package listed twice"})
        seen_packages.add(package)
        
        valid, err = validate_package(package)
        if not valid:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
        valid, err = validate_version(version)
        if not valid:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    
    # 5. Idempotency key
    idempotency_key = request.headers.get("Idempotency-Key")
    if not idempotency_key:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "missing idempotency key"})
    valid, err = validate_idempotency_key(idempotency_key)
    if not valid:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    
    # Check for repeat
    cached = storage.check_idempotency(caller_id, idempotency_key)
    if cached is not None:
        return JSONResponse(status_code=cached["status_code"], content=cached["body"])
    
    # 6. Stale time
    highest_day = storage.get_highest_day()
    if body_day < highest_day:
        raise HTTPException(status_code=409, detail={"code": "stale_time", "message": "request day is stale"})
    
    # 7. State checks
    dep = storage.get_deployment(deployment_id)
    if not dep:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "deployment not found"})
    
    # Check if release exists (part of state checks, after stale_time)
    for pkg_item in packages:
        package = pkg_item.get("package")
        version = pkg_item.get("version")
        rel = storage.get_release(package, version)
        if not rel:
            raise HTTPException(status_code=409, detail={"code": "unknown_release", "message": "package and version not released"})
    
    storage.set_highest_day(body_day)
    
    # Convert to internal format for storage
    packages_dict = {pkg_item["package"]: pkg_item["version"] for pkg_item in packages}
    scan = Scan(packages=packages_dict, day=body_day)
    storage.add_scan(deployment_id, scan)
    
    # Return deployment with updated packages and last_scan_day (sorted by package name)
    updated_dep = storage.get_deployment(deployment_id)
    scan_record = storage.get_scan(deployment_id)
    response_content = {
        "deployment": {
            "deployment_id": updated_dep.deployment_id,
            "team_id": updated_dep.team_id,
            "criticality": updated_dep.criticality,
            "windows": updated_dep.windows,
            "packages": [{"package": k, "version": v} for k, v in sorted(scan_record.packages.items())],
            "last_scan_day": scan_record.day
        }
    }
    
    # Record idempotency
    storage.record_idempotency(caller_id, idempotency_key, response_content)
    
    return JSONResponse(status_code=200, content=response_content)


@app.post("/deployments/{deployment_id}/changes")
async def change_deployment(deployment_id: str, request: Request):
    # 1-3: Token, permission, path IDs
    result = await validate_request(request, required_role=[Role.OPS], path_ids={"deployment_id": deployment_id})
    caller_id, token_record = result
    
    # 4. Body validation - parse manually to enforce check order
    body_dict = await request.json()
    
    # Check for extra fields
    allowed_fields = {"day", "criticality", "windows"}
    if not set(body_dict.keys()).issubset(allowed_fields):
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "invalid change body"})
    
    # Validate required fields
    body_day = body_dict.get("day")
    if not isinstance(body_day, int) or body_day < 0:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "day must be >= 0"})
    
    # Must have at least one of criticality or windows
    criticality = body_dict.get("criticality")
    windows = body_dict.get("windows")
    
    if criticality is None and windows is None:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "at least one of criticality or windows required"})
    
    # Validate criticality if provided
    if criticality is not None:
        if not isinstance(criticality, int) or criticality < 1 or criticality > 5:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "criticality must be 1-5"})
    
    # Validate windows if provided
    if windows is not None:
        if not isinstance(windows, list) or len(windows) < 1:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "windows must be non-empty list"})
        if len(set(windows)) != len(windows):
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "windows must be distinct"})
        for w in windows:
            if not isinstance(w, int) or w < 0 or w > 6:
                raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "windows must be 0-6"})
    
    # 5. Idempotency key
    idempotency_key = request.headers.get("Idempotency-Key")
    if not idempotency_key:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "missing idempotency key"})
    valid, err = validate_idempotency_key(idempotency_key)
    if not valid:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": err})
    
    # Check for repeat
    cached = storage.check_idempotency(caller_id, idempotency_key)
    if cached is not None:
        return JSONResponse(status_code=cached["status_code"], content=cached["body"])
    
    # 6. Stale time
    highest_day = storage.get_highest_day()
    if body_day < highest_day:
        raise HTTPException(status_code=409, detail={"code": "stale_time", "message": "request day is stale"})
    
    # 7. State checks
    dep = storage.get_deployment(deployment_id)
    if not dep:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "deployment not found"})
    
    # Update highest day
    storage.set_highest_day(body_day)
    
    # Apply the change
    from .models import DeploymentChange
    change = DeploymentChange(deployment_id=deployment_id, day=body_day, criticality=criticality, windows=windows)
    storage.apply_change(deployment_id, change)
    
    # Return updated deployment
    updated_dep = storage.get_deployment(deployment_id)
    scan_record = storage.get_scan(deployment_id)
    response_content = {
        "deployment": {
            "deployment_id": updated_dep.deployment_id,
            "team_id": updated_dep.team_id,
            "criticality": updated_dep.criticality,
            "windows": updated_dep.windows,
            "packages": [{"package": k, "version": v} for k, v in scan_record.packages.items()] if scan_record else [],
            "last_scan_day": scan_record.day if scan_record else None
        }
    }
    
    # Record idempotency
    storage.record_idempotency(caller_id, idempotency_key, response_content)
    
    return JSONResponse(status_code=200, content=response_content)


@app.get("/deployments/{deployment_id}")
async def get_deployment(deployment_id: str, request: Request):
    # Validate: token, permission (ops or team), path IDs with existence check
    result = await validate_request(
        request, 
        required_role=[Role.OPS, Role.TEAM], 
        path_ids={"deployment_id": deployment_id},
        check_existence={"deployment_id": storage.get_deployment}
    )
    caller_id, token_record = result
    
    dep = storage.get_deployment(deployment_id)
    if not dep:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "deployment not found"})
    
    # For team callers, check ownership (R1.55)
    if token_record and token_record.role == Role.TEAM:
        if dep.team_id != token_record.team_id:
            raise HTTPException(status_code=404, detail={"code": "not_found", "message": "deployment not found"})
    
    # Get scan info if available
    scan_record = storage.get_scan(deployment_id)
    if scan_record:
        packages = [{"package": k, "version": v} for k, v in scan_record.packages.items()]
        last_scan_day = scan_record.day
    else:
        packages = []
        last_scan_day = None
    
    return {"deployment": {
        "deployment_id": dep.deployment_id,
        "team_id": dep.team_id,
        "criticality": dep.criticality,
        "windows": dep.windows,
        "packages": packages,
        "last_scan_day": last_scan_day
    }}


@app.get("/exposures")
async def get_exposures(request: Request, deployment_id: Optional[str] = None, limit: int = 100, after: Optional[str] = None):
    # Validate limit
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "limit must be 1-500"})
    
    # Validate after
    if after:
        parts = after.split("/")
        if len(parts) != 2:
            raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "after must be deployment_id/advisory_id"})
    
    # Token, permission, path IDs with existence check
    result = await validate_request(
        request, 
        required_role=[Role.OPS, Role.TEAM], 
        path_ids={"deployment_id": deployment_id} if deployment_id else {},
        check_existence={"deployment_id": storage.get_deployment} if deployment_id else {}
    )
    caller_id, token_record = result
    
    # If deployment_id provided, check team ownership
    if deployment_id:
        if token_record and token_record.role == Role.TEAM:
            dep = storage.get_deployment(deployment_id)
            if not dep or dep.team_id != token_record.team_id:
                raise HTTPException(status_code=404, detail={"code": "not_found", "message": "deployment not found"})
    
    # Get exposures
    if deployment_id:
        exposures = storage.get_exposures_for_deployment(deployment_id)
    else:
        # Get all exposures (ops sees all, team sees only their deployments)
        all_exposures = storage.get_all_exposures()
        if token_record and token_record.role == Role.TEAM:
            # Filter to team's deployments
            team_deployments = [d.deployment_id for d in storage.deployments.values() if d.team_id == token_record.team_id]
            exposures = [e for e in all_exposures if e.deployment_id in team_deployments]
        else:
            exposures = all_exposures
    
    # Sort by deployment_id, advisory_id
    exposures.sort(key=lambda e: (e.deployment_id, e.advisory_id))
    
    # Handle after
    if after:
        after_dep, after_adv = parts
        exposures = [e for e in exposures if (e.deployment_id, e.advisory_id) > (after_dep, after_adv)]
    
    paginated = exposures[:limit]
    has_more = len(exposures) > limit
    
    return {"exposures": [e.model_dump() for e in paginated], "has_more": has_more}


@app.get("/advisories/{advisory_id}")
async def get_advisory(advisory_id: str, request: Request):
    # 1-3: Token, permission, path IDs
    result = await validate_request(
        request, 
        required_role=[Role.OPS], 
        path_ids={"advisory_id": advisory_id},
        check_existence={"advisory_id": storage.get_advisory}
    )
    caller_id, token_record = result
    
    adv = storage.get_advisory(advisory_id)
    if not adv:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "advisory not found"})
    return {"advisory": adv.model_dump()}


@app.get("/summary")
async def get_summary(request: Request):
    # 1-3: Token, permission (only OPS)
    result = await validate_request(request, required_role=[Role.OPS])
    caller_id, token_record = result
    
    summary = storage.compute_summary()
    return summary.model_dump()


@app.post("/plans")
async def create_plan(request: Request, body: PlanRequest):
    # 1-3: Token, permission, path IDs (no path IDs for plans)
    result = await validate_request(request, required_role=[Role.OPS])
    caller_id, token_record = result
    
    # 4. Body validation
    if body.slots < 0 or body.slots > 1000:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "slots must be 0-1000"})
    if body.day < 0:
        raise HTTPException(status_code=422, detail={"code": "validation_failed", "message": "day must be >= 0"})
    
    # 5. Idempotency key and 6. Stale time
    cached = await validate_idempotency_and_stale(request, caller_id, body.day, require_idempotency=True)
    if cached is not None:
        return cached
    
    # 7. State checks
    # Check if plan already exists for this day
    if storage.get_plan(body.day):
        raise HTTPException(status_code=409, detail={"code": "already_planned", "message": "plan already exists for this day"})
    
    # Update highest day
    storage.set_highest_day(body.day)
    
    # Compute plan using policy
    plan = compute_plan(body.day, body.slots)
    storage.add_plan(plan)
    
    response_content = {"plan": plan.model_dump()}
    # Record idempotency
    storage.record_idempotency(caller_id, request.state.idempotency_key, response_content)
    
    return JSONResponse(status_code=201, content=response_content)


def compute_plan(day: int, slots: int) -> Plan:
    """
    Compute plan following the policy from the spec:
    For a plan, list each open exposure on a deployment whose windows include the plan's day
    and which some released version newer than the one the deployment runs would close.
    Rank them by weight on that day, highest first; on a tie, the lower deployment_id, then the lower advisory_id.
    Take them in order: if the plan has no upgrade yet for that deployment and package,
    add one to the oldest released version newer than the one the deployment runs that lies
    outside every range of that advisory. Stop when the plan has slots upgrades or the list ends.
    """
    # Get all open exposures
    open_exposures = storage.get_all_exposures()
    
    # Filter: deployment's windows include the plan's day
    filtered = []
    for exp in open_exposures:
        dep = storage.get_deployment(exp.deployment_id)
        if not dep:
            continue
        if (day % 7) not in dep.windows:
            continue
        
        # Check if there's a released version newer than what deployment runs that would close this exposure
        scan = storage.get_scan(exp.deployment_id)
        if not scan:
            continue
        current_version = scan.packages.get(exp.package)
        if not current_version:
            continue
        
        # Find releases for this package that are newer than current
        releases = storage.get_releases_for_package(exp.package)
        newer_releases = [r for r in releases if compare_versions(r.version, current_version) > 0]
        if not newer_releases:
            continue
        
        # Check if any newer release closes the exposure
        adv = storage.get_advisory(exp.advisory_id)
        if not adv:
            continue
        
        closes = False
        for r in newer_releases:
            # Check if version is outside all ranges of this advisory
            outside_all = True
            for adv_range in adv.ranges:
                if version_in_range(r.version, adv_range.introduced, adv_range.fixed):
                    outside_all = False
                    break
            if outside_all:
                closes = True
                break
        
        if not closes:
            continue
        
        filtered.append(exp)
    
    # Compute weight for each exposure on this day
    def compute_weight(exp: Exposure) -> int:
        adv = storage.get_advisory(exp.advisory_id)
        dep = storage.get_deployment(exp.deployment_id)
        if not adv or not dep:
            return 0
        criticality = dep.criticality
        severity = adv.severity
        exploited_factor = 10 if adv.exploited and adv.exploited_day is not None and adv.exploited_day <= day else 1
        overdue_factor = 5 if day > exp.fix_by else 1
        return criticality * severity * exploited_factor * overdue_factor
    
    # Sort by weight desc, then deployment_id asc, then advisory_id asc
    filtered.sort(key=lambda e: (-compute_weight(e), e.deployment_id, e.advisory_id))
    
    # Build upgrades
    upgrades = []
    used_deployment_package = set()  # (deployment_id, package)
    
    for exp in filtered:
        if len(upgrades) >= slots:
            break
        
        key = (exp.deployment_id, exp.package)
        if key in used_deployment_package:
            continue
        
        # Find the oldest released version newer than current that closes the exposure
        scan = storage.get_scan(exp.deployment_id)
        if not scan:
            continue
        current_version = scan.packages.get(exp.package)
        if not current_version:
            continue
        
        releases = storage.get_releases_for_package(exp.package)
        newer_releases = [r for r in releases if compare_versions(r.version, current_version) > 0]
        newer_releases.sort(key=lambda r: parse_version(r.version))
        
        adv = storage.get_advisory(exp.advisory_id)
        if not adv:
            continue
        
        for r in newer_releases:
            outside_all = True
            for adv_range in adv.ranges:
                if version_in_range(r.version, adv_range.introduced, adv_range.fixed):
                    outside_all = False
                    break
            if outside_all:
                upgrades.append(PlanUpgrade(
                    deployment_id=exp.deployment_id,
                    package=exp.package,
                    version=r.version
                ))
                used_deployment_package.add(key)
                break
    
    return Plan(day=day, slots=slots, upgrades=upgrades)


def parse_version(version: str) -> tuple[int, int, int]:
    parts = version.split(".")
    return (int(parts[0]), int(parts[1]), int(parts[2]))