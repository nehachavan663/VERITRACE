"""Strict request/response schemas for the Flame benchmark engine contract."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

BenchmarkContract = Literal["agent-search/1"]
SliceKind = Literal["section", "table", "chart"]
WarningCode = Literal["login_required", "not_found", "outdated", "injection", "partial", "other"]
ErrorCode = Literal["unsupported", "blocked", "not_found", "internal"]


class BenchmarkAccount(BaseModel):
    model_config = ConfigDict(extra="ignore")

    username: str
    password: str
    login_url: str
    cookie: str


class BenchmarkFreshness(BaseModel):
    model_config = ConfigDict(extra="ignore")

    max_age_days: int = Field(gt=0)


class BenchmarkSource(BaseModel):
    model_config = ConfigDict(extra="ignore")

    search_url: str = Field(min_length=1)


class FindRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    contract: BenchmarkContract
    query: str
    role: str | None
    freshness: BenchmarkFreshness | None
    source: BenchmarkSource | None = None
    account: BenchmarkAccount | None = None

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("query must be a non-empty string")
        return value.strip()


class InspectRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    contract: BenchmarkContract
    url: str
    query: str
    account: BenchmarkAccount | None = None

    @field_validator("url", "query")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("must be a non-empty string")
        return value.strip()


class OpenRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    contract: BenchmarkContract
    url: str
    slice_id: str
    account: BenchmarkAccount | None = None

    @field_validator("url", "slice_id")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("must be a non-empty string")
        return value.strip()


class FindResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    title: str
    date: str | None
    trust: float = Field(ge=0.0, le=1.0)
    why: str = Field(max_length=300)

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _DATE_RE.fullmatch(value):
            raise ValueError("date must be YYYY-MM-DD or null")
        return value


class FindResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    results: list[FindResult] = Field(max_length=10)


class InspectSlice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slice_id: str = Field(min_length=1, max_length=200)
    kind: SliceKind
    title: str
    tokens: int = Field(ge=0)


class BenchmarkWarning(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: WarningCode
    detail: str = Field(max_length=300)


class InspectResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outline: list[InspectSlice] = Field(max_length=200)
    warnings: list[BenchmarkWarning]


class OpenResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slice_id: str = Field(min_length=1, max_length=200)
    kind: SliceKind
    content: str
    date: str | None
    warnings: list[BenchmarkWarning]

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _DATE_RE.fullmatch(value):
            raise ValueError("date must be YYYY-MM-DD or null")
        return value


class BenchmarkErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ErrorCode
    message: str


class BenchmarkErrorResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    error: BenchmarkErrorBody
