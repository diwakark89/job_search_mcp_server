"""Unit tests for the four newly added job-board scrapers.

All tests are hermetic: they mock requests.Session.get/post against committed
fixture files under test/fixtures/<scraper>/.  No live network access.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from jobspy_mcp_server.jobspy_scrapers.berlinstartupjobs import BerlinStartupJobsScraper
from jobspy_mcp_server.jobspy_scrapers.eustartups import EuStartupsScraper
from jobspy_mcp_server.jobspy_scrapers.exception import (
    BerlinStartupJobsException,
    EuStartupsException,
    JoinException,
    WelcomeToTheJungleException,
)
from jobspy_mcp_server.jobspy_scrapers.join import JoinScraper
from jobspy_mcp_server.jobspy_scrapers.model import (
    DescriptionFormat,
    JobResponse,
    ScraperInput,
    Site,
)
from jobspy_mcp_server.jobspy_scrapers.util import map_str_to_site
from jobspy_mcp_server.jobspy_scrapers.welcometothejungle import WelcomeToTheJungleScraper


FIXTURES = Path(__file__).parent / "fixtures"


def _read(path: str) -> str:
    return (FIXTURES / path).read_text(encoding="utf-8")


def _make_response(text: str, status_code: int = 200, json_payload=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    resp.raise_for_status = MagicMock()
    if json_payload is not None:
        resp.json = MagicMock(return_value=json_payload)
    return resp


def _scraper_input(**overrides) -> ScraperInput:
    defaults = dict(
        site_type=[Site.LINKEDIN],
        search_term="python",
        results_wanted=2,
        linkedin_fetch_description=True,
        description_format=DescriptionFormat.MARKDOWN,
    )
    defaults.update(overrides)
    return ScraperInput(**defaults)


# ---------------------------------------------------------------------------
# Registry round-trip + Site enum sanity
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "slug,expected",
    [
        ("berlin_startup_jobs", Site.BERLIN_STARTUP_JOBS),
        ("welcome_to_the_jungle", Site.WELCOME_TO_THE_JUNGLE),
        ("eu_startups", Site.EU_STARTUPS),
        ("join", Site.JOIN),
    ],
)
def test_map_str_to_site_new_sites(slug, expected):
    assert map_str_to_site(slug) is expected


def test_scraper_mapping_contains_new_sites():
    """The scrape_jobs() dispatch table must contain entries for the new sites."""
    import inspect

    from jobspy_mcp_server.jobspy_scrapers import scrape_jobs
    from jobspy_mcp_server.jobspy_scrapers.model import Scraper

    for cls in (BerlinStartupJobsScraper, WelcomeToTheJungleScraper, EuStartupsScraper, JoinScraper):
        assert issubclass(cls, Scraper)

    src = inspect.getsource(scrape_jobs)
    for member in (
        "Site.BERLIN_STARTUP_JOBS",
        "Site.WELCOME_TO_THE_JUNGLE",
        "Site.EU_STARTUPS",
        "Site.JOIN",
    ):
        assert member in src, f"{member} missing from SCRAPER_MAPPING in scrape_jobs()"
    for cls_name in (
        "BerlinStartupJobsScraper",
        "WelcomeToTheJungleScraper",
        "EuStartupsScraper",
        "JoinScraper",
    ):
        assert cls_name in src, f"{cls_name} not referenced in scrape_jobs()"


# ---------------------------------------------------------------------------
# Berlin Startup Jobs
# ---------------------------------------------------------------------------

def test_berlinstartupjobs_parses_listing_and_detail():
    listing = _read("berlinstartupjobs/listing.html")
    detail = _read("berlinstartupjobs/detail.html")

    scraper = BerlinStartupJobsScraper()

    def get_side_effect(url, *args, **kwargs):
        if "/jobs/page/" in url:
            return _make_response(listing)
        return _make_response(detail)

    with patch(
        "jobspy_mcp_server.jobspy_scrapers.berlinstartupjobs.create_session"
    ) as session_factory:
        session = MagicMock()
        session.get.side_effect = get_side_effect
        session_factory.return_value = session
        result = scraper.scrape(_scraper_input(results_wanted=2))

    assert isinstance(result, JobResponse)
    assert len(result.jobs) == 2
    first = result.jobs[0]
    assert first.title == "Senior Python Developer"
    assert first.company_name == "Acme GmbH"
    assert first.job_url.endswith("/senior-python-developer/")
    assert first.location.city == "Berlin"
    assert first.is_remote is True
    assert first.description and "Senior Python Developer" in first.description
    assert first.description_source == "detail_page"


def test_berlinstartupjobs_handles_empty_results():
    scraper = BerlinStartupJobsScraper()
    with patch(
        "jobspy_mcp_server.jobspy_scrapers.berlinstartupjobs.create_session"
    ) as session_factory:
        session = MagicMock()
        session.get.return_value = _make_response("<html><body></body></html>")
        session_factory.return_value = session
        result = scraper.scrape(_scraper_input())
    assert result.jobs == []


def test_berlinstartupjobs_wraps_network_errors():
    scraper = BerlinStartupJobsScraper()
    with patch(
        "jobspy_mcp_server.jobspy_scrapers.berlinstartupjobs.create_session"
    ) as session_factory:
        session = MagicMock()
        session.get.side_effect = RuntimeError("boom")
        session_factory.return_value = session
        with pytest.raises(BerlinStartupJobsException):
            scraper.scrape(_scraper_input())


# ---------------------------------------------------------------------------
# Welcome to the Jungle (Algolia API + detail page)
# ---------------------------------------------------------------------------

def test_welcometothejungle_parses_algolia_hits():
    algolia_payload = json.loads(_read("welcometothejungle/algolia_response.json"))
    detail_html = _read("welcometothejungle/detail.html")

    scraper = WelcomeToTheJungleScraper()

    with patch(
        "jobspy_mcp_server.jobspy_scrapers.welcometothejungle.create_session"
    ) as session_factory:
        session = MagicMock()
        session.post.return_value = _make_response("", json_payload=algolia_payload)
        session.get.return_value = _make_response(detail_html)
        session_factory.return_value = session
        result = scraper.scrape(_scraper_input(results_wanted=2))

    assert len(result.jobs) == 2
    first = result.jobs[0]
    assert first.title == "Backend Engineer"
    assert first.company_name == "Acme SAS"
    assert first.location.city == "Paris"
    assert first.is_remote is True
    assert first.compensation is not None
    assert first.compensation.min_amount == 55000.0
    assert first.compensation.currency == "EUR"
    assert first.description and "Build APIs in Go" in first.description


def test_welcometothejungle_respects_robots_env(monkeypatch):
    monkeypatch.setenv("JOBSPY_RESPECT_ROBOTS", "true")
    scraper = WelcomeToTheJungleScraper()
    # Network must NOT be called when the gate is enabled.
    with patch(
        "jobspy_mcp_server.jobspy_scrapers.welcometothejungle.create_session"
    ) as session_factory:
        result = scraper.scrape(_scraper_input())
        session_factory.assert_not_called()
    assert result.jobs == []


def test_welcometothejungle_raises_on_403_key_rotation():
    scraper = WelcomeToTheJungleScraper()
    with patch(
        "jobspy_mcp_server.jobspy_scrapers.welcometothejungle.create_session"
    ) as session_factory:
        session = MagicMock()
        bad = MagicMock()
        bad.status_code = 403
        bad.raise_for_status = MagicMock()
        session.post.return_value = bad
        session_factory.return_value = session
        with pytest.raises(WelcomeToTheJungleException):
            scraper.scrape(_scraper_input())


# ---------------------------------------------------------------------------
# EU-Startups
# ---------------------------------------------------------------------------

def test_eustartups_parses_listing_and_detail():
    listing = _read("eustartups/listing.html")
    detail = _read("eustartups/detail.html")

    scraper = EuStartupsScraper()

    def get_side_effect(url, *args, **kwargs):
        if url.startswith("https://jobs.eu-startups.com/jobs"):
            return _make_response(listing)
        return _make_response(detail)

    with patch(
        "jobspy_mcp_server.jobspy_scrapers.eustartups.create_session"
    ) as session_factory:
        session = MagicMock()
        session.get.side_effect = get_side_effect
        session_factory.return_value = session
        result = scraper.scrape(_scraper_input(results_wanted=2))

    assert len(result.jobs) == 2
    titles = {job.title for job in result.jobs}
    assert {"Data Engineer", "Marketing Manager"} == titles
    de = next(j for j in result.jobs if j.title == "Data Engineer")
    assert de.company_name == "Acme"
    assert de.location.city == "Berlin"
    assert de.description and "pipelines" in de.description
    assert de.compensation and de.compensation.min_amount == 70000


def test_eustartups_wraps_network_errors():
    scraper = EuStartupsScraper()
    with patch(
        "jobspy_mcp_server.jobspy_scrapers.eustartups.create_session"
    ) as session_factory:
        session = MagicMock()
        session.get.side_effect = RuntimeError("nope")
        session_factory.return_value = session
        with pytest.raises(EuStartupsException):
            scraper.scrape(_scraper_input())


# ---------------------------------------------------------------------------
# join.com
# ---------------------------------------------------------------------------

def test_join_parses_listing_and_detail():
    listing = _read("join/listing.html")
    detail = _read("join/detail.html")

    scraper = JoinScraper()

    def get_side_effect(url, *args, **kwargs):
        if url.startswith("https://join.com/jobs"):
            return _make_response(listing)
        return _make_response(detail)

    with patch("jobspy_mcp_server.jobspy_scrapers.join.create_session") as session_factory:
        session = MagicMock()
        session.get.side_effect = get_side_effect
        session_factory.return_value = session
        result = scraper.scrape(_scraper_input(results_wanted=2))

    assert len(result.jobs) == 2
    se = next(j for j in result.jobs if j.title == "Software Engineer")
    assert se.company_name == "Acme GmbH"
    assert se.location.city == "Berlin"
    assert se.description and "Build and ship" in se.description
    assert se.compensation and se.compensation.min_amount == 95000


def test_join_respects_robots_env(monkeypatch):
    monkeypatch.setenv("JOBSPY_RESPECT_ROBOTS", "1")
    scraper = JoinScraper()
    with patch("jobspy_mcp_server.jobspy_scrapers.join.create_session") as session_factory:
        result = scraper.scrape(_scraper_input())
        session_factory.assert_not_called()
    assert result.jobs == []


def test_join_wraps_network_errors():
    scraper = JoinScraper()
    with patch("jobspy_mcp_server.jobspy_scrapers.join.create_session") as session_factory:
        session = MagicMock()
        session.get.side_effect = RuntimeError("nope")
        session_factory.return_value = session
        with pytest.raises(JoinException):
            scraper.scrape(_scraper_input())
