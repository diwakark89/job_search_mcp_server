from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any, TypedDict
from urllib.parse import parse_qs, urlparse

import pandas as pd

from jobspy_mcp_server.jobspy_scrapers.model import normalize_description_source


class NormalizedJob(TypedDict):
    id: str
    external_id: str | None
    company_name: str | None
    role_title: str | None
    description: str | None
    description_source: str | None
    job_url: str | None
    location: str | None
    language: str
    source_platform: str | None
    scraped_at: str
    content_hash: str


class ErrorDetail(TypedDict):
    code: str
    message: str


_COMMON_QUERY_PARAM_KEYS = (
    "currentJobId",
    "jk",
    "vjk",
    "jl",
    "jobid",
    "job_id",
    "htidocid",
    "listing_key",
    "lvk",
)

_NUMERIC_TRAILING_SEGMENT_PATTERN = re.compile(
    r"[-/](?P<value>\d{5,})(?:[/?#]|$)",
    re.IGNORECASE,
)

_SITE_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    "linkedin": (
        re.compile(r"/jobs/view/(?P<value>[^/?#]+)", re.IGNORECASE),
        re.compile(r"[?&]currentJobId=(?P<value>[^&#]+)", re.IGNORECASE),
    ),
    "indeed": (
        re.compile(r"/job/(?P<value>[^/?#]+)", re.IGNORECASE),
        re.compile(r"/viewjob/(?P<value>[^/?#]+)", re.IGNORECASE),
        re.compile(r"[?&]jk=(?P<value>[^&#]+)", re.IGNORECASE),
    ),
    "glassdoor": (
        re.compile(r"[?&]jl=(?P<value>[^&#]+)", re.IGNORECASE),
    ),
    "zip_recruiter": (
        re.compile(r"[?&]lvk=(?P<value>[^&#]+)", re.IGNORECASE),
    ),
    "google": (
        re.compile(r"[?&]htidocid=(?P<value>[^&#]+)", re.IGNORECASE),
    ),
    "naukri": (
        _NUMERIC_TRAILING_SEGMENT_PATTERN,
    ),
    "stepstone": (
        re.compile(r"-(?P<value>\d{5,})(?:-[^/?#]+)?(?:\.html)?(?:[/?#]|$)", re.IGNORECASE),
    ),
    "xing": (
        re.compile(r"/jobs/.+?-(?P<value>\d{5,})(?:[/?#]|$)", re.IGNORECASE),
    ),
    "bayt": (
        _NUMERIC_TRAILING_SEGMENT_PATTERN,
    ),
}


def build_jobs_success_envelope(
    jobs: list[dict[str, Any]],
    *,
    site_errors: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"ok": True, "jobs": jobs, "error": None}
    if site_errors:
        payload["site_errors"] = site_errors
        payload["site_error_summary"] = _build_site_error_summary(site_errors)
    return payload


def _build_site_error_summary(site_errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for item in site_errors:
        site = str(item.get("site") or "unknown")
        message = str(item.get("message") or "unknown error")
        city = item.get("city")
        key = (site, message)
        if key not in grouped:
            grouped[key] = {
                "site": site,
                "message": message,
                "count": 0,
                "cities": [],
            }
        grouped[key]["count"] += 1
        if city and city not in grouped[key]["cities"]:
            grouped[key]["cities"].append(city)

    summary = list(grouped.values())
    summary.sort(key=lambda entry: (entry["site"], -entry["count"]))
    return summary


def build_data_success_envelope(**data: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"ok": True, "error": None}
    payload.update(data)
    return payload


def build_error_envelope(code: str, message: str, **data: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "ok": False,
        "error": {"code": code, "message": message},
    }
    payload.update(data)
    return payload


def serialize_json_payload(payload: Any, *, indent: int | None = None) -> str:
    return json.dumps(payload, indent=indent, default=str)


def build_jobs_json_payload(jobs_df: pd.DataFrame, scraped_at: datetime | None = None) -> list[NormalizedJob]:
    """Convert a JobSpy DataFrame into the strict normalized JSON schema."""
    timestamp = (scraped_at or datetime.now(timezone.utc)).isoformat()
    normalized_jobs: list[NormalizedJob] = []

    for _, job in jobs_df.iterrows():
        source_platform = _optional_text(job.get("site"))
        job_url = _optional_text(job.get("job_url"))
        company_name = _optional_text(job.get("company"))
        role_title = _optional_text(job.get("title"))
        location = _optional_text(job.get("location"))
        description = _optional_text(job.get("description"))
        description_source = normalize_description_source(job.get("description_source"))

        normalized_jobs.append(
            {
                "id": str(uuid.uuid4()),
                "external_id": _build_external_id(source_platform, job_url),
                "company_name": company_name,
                "role_title": role_title,
                "description": description,
                "description_source": description_source,
                "job_url": job_url,
                "location": location,
                "language": "English",
                "source_platform": source_platform,
                "scraped_at": timestamp,
                "content_hash": _build_content_hash(role_title, company_name, location),
            }
        )

    return normalized_jobs


def _build_external_id(source_platform: str | None, job_url: str | None) -> str | None:
    if not source_platform or not job_url:
        return None

    extracted_value = _extract_external_value(source_platform, job_url)
    if not extracted_value:
        return None
    return f"{source_platform}_{extracted_value}"


def _extract_external_value(source_platform: str, job_url: str) -> str | None:
    patterns = _SITE_PATTERNS.get(source_platform, ())
    for pattern in patterns:
        match = pattern.search(job_url)
        if match:
            return _normalize_external_value(match.group("value"))

    parsed_url = urlparse(job_url)
    query_values = parse_qs(parsed_url.query)
    for key in _COMMON_QUERY_PARAM_KEYS:
        values = query_values.get(key)
        if values:
            return _normalize_external_value(values[0])

    path_segments = [segment for segment in parsed_url.path.split("/") if segment]
    for segment in reversed(path_segments):
        normalized_segment = _normalize_external_value(segment)
        if normalized_segment and re.search(r"\d", normalized_segment):
            return normalized_segment

    return None


def _build_content_hash(role_title: str | None, company_name: str | None, location: str | None) -> str:
    fingerprint = "|".join(
        _hash_text(value) for value in (role_title, company_name, location)
    )
    return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()


def _optional_text(value: object) -> str | None:
    if pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def _hash_text(value: str | None) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", value).strip().lower()


def _normalize_external_value(value: str) -> str | None:
    normalized = value.strip().strip("/")
    normalized = normalized.split("?")[0].split("#")[0]
    return normalized or None