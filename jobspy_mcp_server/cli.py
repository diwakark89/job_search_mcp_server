#!/usr/bin/env python3
"""
Standalone CLI for JobSpy job search.

Provides a direct command-line interface for searching jobs without MCP protocol
overhead. Designed to be called by OpenClaw's exec tool or any shell.

Usage:
    jobspy-search "software engineer" --cities Munich,Berlin --country Germany --sites linkedin,indeed
    jobspy-search "data scientist" --remote --results 5 --hours-old 48
"""

import argparse
import json
import sys

from jobspy_mcp_server.json_output import build_jobs_json_payload
from jobspy_mcp_server.jobspy_scrapers import scrape_jobs
from jobspy_mcp_server.preferences import derive_runtime_defaults, load_search_preferences

VALID_SITES = [
    "linkedin", "indeed", "glassdoor", "zip_recruiter",
    "google", "bayt", "naukri", "stepstone", "xing",
]


def _print_json(payload: object, exit_code: int) -> None:
    print(json.dumps(payload, indent=2, default=str))
    sys.exit(exit_code)


def _print_success_envelope(jobs: list[dict], exit_code: int = 0) -> None:
    _print_json({"ok": True, "jobs": jobs, "error": None}, exit_code)


def _print_error_envelope(code: str, message: str, exit_code: int = 1) -> None:
    _print_json(
        {
            "ok": False,
            "jobs": [],
            "error": {"code": code, "message": message},
        },
        exit_code,
    )


def main() -> None:
    """Entry point for the jobspy-search CLI."""
    parser = argparse.ArgumentParser(
        prog="jobspy-search",
        description="Search for jobs across multiple job boards",
    )
    parser.add_argument(
        "search_term",
        nargs="?",
        default=None,
        help="Job search keywords (e.g. 'software engineer', 'data scientist')",
    )
    parser.add_argument(
        "--cities",
        default=None,
        help="Comma-separated list of cities to search (e.g. 'Munich,Berlin,Darmstadt'). "
             "If specified, search is limited to these cities only.",
    )
    parser.add_argument(
        "--country",
        default=None,
        help="Country for job search (default from preferences; fallback: usa). "
             "Examples: Germany, USA, UK, Canada, India",
    )
    parser.add_argument(
        "--sites",
        default="linkedin",
        help="Comma-separated list of job boards (default: linkedin). "
        f"Valid: {', '.join(VALID_SITES)}",
    )
    parser.add_argument(
        "--results",
        type=int,
        default=10,
        help="Number of results (1-15, default: 10)",
    )
    parser.add_argument(
        "--job-type",
        default=None,
        choices=["fulltime", "parttime", "internship", "contract"],
        help="Type of employment",
    )
    parser.add_argument(
        "--remote",
        action="store_true",
        default=None,
        help="Filter for remote jobs only",
    )
    parser.add_argument(
        "--preferences-file",
        default=None,
        help="Path to resume preferences YAML (default: resume.yaml or assets/resume.yaml)",
    )
    parser.add_argument(
        "--min-salary-eur",
        type=int,
        default=None,
        help="Optional minimum salary filter in EUR (0 disables, default from preferences)",
    )
    parser.add_argument(
        "--seniority",
        default=None,
        choices=["Junior", "Mid", "Senior", "Lead"],
        help="Optional seniority keyword filter",
    )
    parser.add_argument(
        "--hours-old",
        type=int,
        default=24,
        help="Only jobs posted within last N hours (1-72, default: 24)",
    )
    parser.add_argument(
        "--fetch-descriptions",
        action="store_true",
        help="Fetch full job descriptions from LinkedIn/Naukri (slower)",
    )
    args = parser.parse_args()

    preferences = load_search_preferences(args.preferences_file)
    runtime_defaults = derive_runtime_defaults(preferences)

    effective_search_term = args.search_term or runtime_defaults.default_search_term
    if not effective_search_term:
        _print_error_envelope(
            "validation_error",
            "search_term is required when no preferred roles are configured.",
        )

    # Parse cities from comma-separated list
    effective_cities: list[str] = []
    if args.cities:
        effective_cities = [city.strip() for city in args.cities.split(",") if city.strip()]
    elif runtime_defaults.default_cities:
        effective_cities = runtime_defaults.default_cities
    
    effective_country = args.country or runtime_defaults.default_country_indeed
    effective_remote = args.remote if args.remote is not None else runtime_defaults.prefer_remote

    # Parse and validate sites
    site_list = [s.strip() for s in args.sites.split(",") if s.strip()]
    invalid = [s for s in site_list if s not in VALID_SITES]
    if invalid:
        _print_error_envelope("validation_error", f"Invalid sites: {invalid}. Valid: {VALID_SITES}")
    if not site_list:
        _print_error_envelope("validation_error", "At least 1 site must be specified.")
    if len(site_list) > 3:
        _print_error_envelope("validation_error", f"Maximum 3 sites per request, got {len(site_list)}.")

    # Clamp numeric parameters to safe ranges
    results_wanted = min(max(args.results, 1), 15)
    hours_old = min(max(args.hours_old, 1), 72)

    try:
        jobs_df = scrape_jobs(
            site_name=site_list,
            search_term=effective_search_term,
            cities=effective_cities,
            results_wanted=results_wanted,
            job_type=args.job_type,
            is_remote=effective_remote,
            hours_old=hours_old,
            country_indeed=effective_country,
            linkedin_fetch_description=args.fetch_descriptions,
            verbose=0,
            description_format="markdown",
        )
    except Exception as e:
        _print_error_envelope("runtime_error", f"Job search failed: {e}")

    if jobs_df.empty:
        _print_success_envelope([], 0)

    jobs_list = build_jobs_json_payload(jobs_df)
    _print_success_envelope(jobs_list, 0)


if __name__ == "__main__":
    main()
