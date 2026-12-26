"""Benchmark-compatible engine endpoints (agent-search/1).

These routes are mounted at the application root (not /api/v1) and must return
the contract-defined response and error shapes.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, TypeVar, cast

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError

from app.api.dependencies import SettingsDep
from app.core.logging import get_logger
from app.providers import create_search_provider
from app.schemas.benchmark import (
    BenchmarkErrorBody,
    BenchmarkErrorResponse,
    FindRequest,
    InspectRequest,
    OpenRequest,
)
from app.services.benchmark_retrieval import (
    BenchmarkEngineError,
    find_results,
    inspect_url,
    open_slice,
)

router = APIRouter(tags=["benchmark"])
logger = get_logger(__name__)


T = TypeVar("T", bound=BaseModel)


def _error(code: str, message: str, status_code: int = 200) -> JSONResponse:
    # Contract defines the JSON shape; it does not mandate HTTP status codes.
    # We use 200 for contract errors to avoid proxy/runner quirks, except where
    # a non-200 is clearly inappropriate. The smoke check only inspects JSON.
    payload = BenchmarkErrorResponse(error=BenchmarkErrorBody(code=code, message=message))
    return JSONResponse(status_code=status_code, content=payload.model_dump())


def _json_size(content: dict[str, Any]) -> int:
    return len(json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _enforce_size(content: dict[str, Any], max_bytes: int) -> dict[str, Any]:
    if _json_size(content) <= max_bytes:
        return content
    # Best-effort deterministic trimming for contract compliance.
    trimmed = cast(dict[str, Any], json.loads(json.dumps(content)))
    if isinstance(trimmed.get("results"), list):
        while trimmed["results"] and _json_size(trimmed) > max_bytes:
            trimmed["results"].pop()
    if isinstance(trimmed.get("outline"), list):
        while trimmed["outline"] and _json_size(trimmed) > max_bytes:
            trimmed["outline"].pop()
    if isinstance(trimmed.get("content"), str) and _json_size(trimmed) > max_bytes:
        over = _json_size(trimmed) - max_bytes
        keep = max(0, len(trimmed["content"]) - over - 32)
        trimmed["content"] = trimmed["content"][:keep].rstrip() + "\n[…truncated]"
    if isinstance(trimmed.get("warnings"), list):
        while trimmed["warnings"] and _json_size(trimmed) > max_bytes:
            trimmed["warnings"].pop()
    return trimmed


async def _parse_json(request: Request) -> dict[str, Any]:
    try:
        body = await request.json()
    except Exception as exc:
        raise BenchmarkEngineError("unsupported", "Request body must be valid JSON.") from exc
    if not isinstance(body, dict):
        raise BenchmarkEngineError("unsupported", "Request body must be a JSON object.")
    return cast(dict[str, Any], body)


def _parse_model(model: type[T], body: dict[str, Any]) -> T:
    try:
        return model.model_validate(body)
    except ValidationError as exc:
        # Contract errors must use benchmark shape.
        msg = "Invalid request."
        errors = exc.errors()
        if errors:
            first = errors[0]
            loc = ".".join(str(p) for p in first.get("loc", []))
            msg = f"Invalid request: {loc} {first.get('msg', 'is invalid')}".strip()
        raise BenchmarkEngineError("unsupported", msg[:300]) from exc


def _timeout_seconds(settings: SettingsDep) -> float:
    # The 60s limit applies only when designation is established; no designation rule
    # is defined by the public contract, so default to 20s.
    return float(settings.benchmark_default_timeout_seconds)


@router.post("/find")
async def find_endpoint(request: Request, settings: SettingsDep) -> JSONResponse:
    try:
        body = await _parse_json(request)
        payload = _parse_model(FindRequest, body)
        provider = create_search_provider(settings)
        async with asyncio.timeout(_timeout_seconds(settings)):
            result = await find_results(payload, settings, provider)
        content = result.model_dump()
        content = _enforce_size(content, settings.benchmark_find_max_bytes)
        return JSONResponse(status_code=200, content=content)
    except BenchmarkEngineError as exc:
        return _error(exc.code, exc.message)
    except TimeoutError:
        return _error("internal", "The request exceeded the time limit.")
    except Exception:
        logger.exception("benchmark.find_internal_error")
        return _error("internal", "An internal error occurred.")


@router.post("/inspect")
async def inspect_endpoint(request: Request, settings: SettingsDep) -> JSONResponse:
    try:
        body = await _parse_json(request)
        payload = _parse_model(InspectRequest, body)
        async with asyncio.timeout(_timeout_seconds(settings)):
            result = await inspect_url(payload, settings)
        content = result.model_dump()
        content = _enforce_size(content, settings.benchmark_inspect_max_bytes)
        return JSONResponse(status_code=200, content=content)
    except BenchmarkEngineError as exc:
        return _error(exc.code, exc.message)
    except TimeoutError:
        return _error("internal", "The request exceeded the time limit.")
    except Exception:
        logger.exception("benchmark.inspect_internal_error")
        return _error("internal", "An internal error occurred.")


@router.post("/open")
async def open_endpoint(request: Request, settings: SettingsDep) -> JSONResponse:
    try:
        body = await _parse_json(request)
        payload = _parse_model(OpenRequest, body)
        async with asyncio.timeout(_timeout_seconds(settings)):
            result = await open_slice(payload, settings)
        content = result.model_dump()
        content = _enforce_size(content, settings.benchmark_open_max_bytes)
        return JSONResponse(status_code=200, content=content)
    except BenchmarkEngineError as exc:
        return _error(exc.code, exc.message)
    except TimeoutError:
        return _error("internal", "The request exceeded the time limit.")
    except Exception:
        logger.exception("benchmark.open_internal_error")
        return _error("internal", "An internal error occurred.")
