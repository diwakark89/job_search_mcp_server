"""Unit tests for JobSpy MCP Server and CLI envelope behavior."""

import asyncio
import json
import uuid
from unittest.mock import MagicMock, Mock, patch

import pandas as pd
import pytest

from jobspy_mcp_server import cli as cli_module
from jobspy_mcp_server.preferences import RuntimePreferenceDefaults, SearchPreferences
from jobspy_mcp_server.server import (
    get_supported_countries,
    get_supported_sites,
    mcp,
    scrape_jobs_tool,
)
from jobspy_mcp_server.guardrails import (
    DISTANCE_MAX,
    DISTANCE_MIN,
    HOURS_OLD_DEFAULT,
    HOURS_OLD_MAX,
    HOURS_OLD_MIN,
    OFFSET_MAX,
    OFFSET_MIN,
    RESULTS_WANTED_DEFAULT,
    RESULTS_WANTED_MAX,
    RESULTS_WANTED_MIN,
    SITES_MAX,
)


def _parse_envelope(payload: str) -> dict:
    parsed = json.loads(payload)
    assert set(parsed.keys()) == {"ok", "jobs", "error"}
    return parsed


@pytest.fixture
def mock_context() -> Mock:
    ctx = Mock()

    async def async_noop(*args, **kwargs):
        # Context methods are awaited by the MCP tool and intentionally no-op in tests.
        pass

    ctx.info = MagicMock(side_effect=async_noop)
    ctx.warning = MagicMock(side_effect=async_noop)
    ctx.error = MagicMock(side_effect=async_noop)
    ctx.report_progress = MagicMock(side_effect=async_noop)
    return ctx


@pytest.fixture
def sample_jobs_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "title": "Python Developer",
                "company": "Tech Corp",
                "location": "San Francisco, CA",
                "site": "indeed",
                "job_type": "fulltime",
                "date_posted": "2024-01-15",
                "min_amount": 80000,
                "max_amount": 120000,
                "currency": "USD",
                "interval": "yearly",
                "is_remote": False,
                "job_url": "https://indeed.com/job/123",
                "description": "We are looking for a Python developer...",
            },
            {
                "title": "Remote Data Scientist",
                "company": "AI Startup",
                "location": "Remote",
                "site": "linkedin",
                "job_type": "fulltime",
                "date_posted": "2024-01-16",
                "min_amount": None,
                "max_amount": None,
                "currency": None,
                "interval": None,
                "is_remote": True,
                "job_url": "https://linkedin.com/job/456",
                "description": "Join our AI team as a data scientist...",
            },
        ]
    )


class TestMCPEnvelopeBehavior:
    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_scrape_jobs_tool_success_returns_envelope(self, mock_scrape_jobs, mock_context, sample_jobs_df):
        mock_scrape_jobs.return_value = sample_jobs_df
        result = asyncio.run(scrape_jobs_tool(search_term="python developer", location="San Francisco, CA", ctx=mock_context))
        payload = _parse_envelope(result)
        assert payload["ok"] is True
        assert payload["error"] is None
        assert len(payload["jobs"]) == 2
        assert payload["jobs"][0]["role_title"] == "Python Developer"
        assert payload["jobs"][0]["company_name"] == "Tech Corp"

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_scrape_jobs_tool_no_results_returns_success_empty_jobs(self, mock_scrape_jobs, mock_context):
        mock_scrape_jobs.return_value = pd.DataFrame()
        result = asyncio.run(scrape_jobs_tool(search_term="nonexistent job", ctx=mock_context))
        payload = _parse_envelope(result)
        assert payload["ok"] is True
        assert payload["jobs"] == []
        assert payload["error"] is None
        mock_context.warning.assert_called_once()

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_scrape_jobs_tool_error_returns_runtime_error(self, mock_scrape_jobs, mock_context):
        mock_scrape_jobs.side_effect = Exception("Network error")
        result = asyncio.run(scrape_jobs_tool(search_term="python developer", ctx=mock_context))
        payload = _parse_envelope(result)
        assert payload["ok"] is False
        assert payload["jobs"] == []
        assert payload["error"]["code"] == "runtime_error"
        assert "Network error" in payload["error"]["message"]

    def test_invalid_sites_return_validation_error(self, mock_context):
        result = asyncio.run(
            scrape_jobs_tool(
                search_term="python developer",
                site_name=["invalid_site", "another_invalid"],
                ctx=mock_context,
            )
        )
        payload = _parse_envelope(result)
        assert payload["ok"] is False
        assert payload["error"]["code"] == "validation_error"
        assert "Invalid site names" in payload["error"]["message"]

    def test_get_supported_countries(self):
        result = get_supported_countries()
        assert "Supported Countries" in result
        assert "USA" in result
        assert "CANADA" in result
        assert "UK" in result

    def test_get_supported_sites(self):
        result = get_supported_sites()
        assert "Supported Job Board Sites" in result
        assert "linkedin" in result
        assert "indeed" in result
        assert "stepstone" in result


def test_server_structure():
    assert mcp is not None
    assert hasattr(mcp, "run")


class TestInputGuardrails:
    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_results_wanted_clamped_to_min(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, results_wanted=0))
        assert mock_scrape.call_args.kwargs["results_wanted"] == RESULTS_WANTED_MIN

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_results_wanted_clamped_to_max(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, results_wanted=50))
        assert mock_scrape.call_args.kwargs["results_wanted"] == RESULTS_WANTED_MAX

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_results_wanted_within_range_unchanged(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, results_wanted=RESULTS_WANTED_DEFAULT))
        assert mock_scrape.call_args.kwargs["results_wanted"] == RESULTS_WANTED_DEFAULT

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_hours_old_clamped_to_min(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, hours_old=0))
        assert mock_scrape.call_args.kwargs["hours_old"] == HOURS_OLD_MIN

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_hours_old_clamped_to_max(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, hours_old=200))
        assert mock_scrape.call_args.kwargs["hours_old"] == HOURS_OLD_MAX

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_hours_old_default_is_24(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context))
        assert mock_scrape.call_args.kwargs["hours_old"] == HOURS_OLD_DEFAULT

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_distance_clamped_to_min(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, distance=0))
        assert mock_scrape.call_args.kwargs["distance"] == DISTANCE_MIN

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_distance_clamped_to_max(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, distance=500))
        assert mock_scrape.call_args.kwargs["distance"] == DISTANCE_MAX

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_offset_clamped_to_min(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, offset=-1))
        assert mock_scrape.call_args.kwargs["offset"] == OFFSET_MIN

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_offset_clamped_to_max(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, offset=5000))
        assert mock_scrape.call_args.kwargs["offset"] == OFFSET_MAX

    def test_site_name_empty_rejected(self, mock_context):
        result = asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, site_name=[]))
        payload = _parse_envelope(result)
        assert payload["ok"] is False
        assert "At least 1 site" in payload["error"]["message"]

    def test_site_name_too_many_rejected(self, mock_context):
        result = asyncio.run(
            scrape_jobs_tool(
                search_term="test",
                ctx=mock_context,
                site_name=["linkedin", "indeed", "google", "glassdoor"],
            )
        )
        payload = _parse_envelope(result)
        assert payload["ok"] is False
        assert f"Maximum {SITES_MAX} sites" in payload["error"]["message"]


class TestNormalizedJobsPayload:
    EXPECTED_JOB_KEYS = {
        "id",
        "external_id",
        "company_name",
        "role_title",
        "description",
        "job_url",
        "location",
        "language",
        "source_platform",
        "scraped_at",
        "content_hash",
    }

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_job_payload_has_expected_fields(self, mock_scrape, mock_context, sample_jobs_df):
        mock_scrape.return_value = sample_jobs_df
        result = asyncio.run(scrape_jobs_tool(search_term="android", ctx=mock_context))
        jobs = _parse_envelope(result)["jobs"]
        assert len(jobs) == 2
        for job in jobs:
            assert set(job.keys()) == self.EXPECTED_JOB_KEYS

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_job_payload_id_is_uuid(self, mock_scrape, mock_context, sample_jobs_df):
        mock_scrape.return_value = sample_jobs_df
        result = asyncio.run(scrape_jobs_tool(search_term="android", ctx=mock_context))
        for job in _parse_envelope(result)["jobs"]:
            parsed_uuid = uuid.UUID(job["id"])
            assert parsed_uuid.version == 4


class TestPreferencePrecedenceMCP:
    @patch("jobspy_mcp_server.server.scrape_jobs")
    @patch("jobspy_mcp_server.server.derive_runtime_defaults")
    @patch("jobspy_mcp_server.server.load_search_preferences")
    def test_mcp_uses_preferences_when_inputs_missing(self, mock_load, mock_derive, mock_scrape, mock_context):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_location="Germany",
            default_country_indeed="germany",
            prefer_remote=True,
            prefer_hybrid=True,
            min_salary_eur=85000,
            seniority="Senior",
        )
        mock_scrape.return_value = pd.DataFrame()

        result = asyncio.run(scrape_jobs_tool(ctx=mock_context))
        payload = _parse_envelope(result)
        assert payload["ok"] is True
        assert mock_scrape.call_args.kwargs["search_term"] == "Senior Software Engineer"
        assert mock_scrape.call_args.kwargs["location"] == "Germany"
        assert mock_scrape.call_args.kwargs["country_indeed"] == "germany"
        assert mock_scrape.call_args.kwargs["is_remote"] is True

    @patch("jobspy_mcp_server.server.scrape_jobs")
    @patch("jobspy_mcp_server.server.derive_runtime_defaults")
    @patch("jobspy_mcp_server.server.load_search_preferences")
    def test_mcp_explicit_inputs_override_preferences(self, mock_load, mock_derive, mock_scrape, mock_context):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_location="Germany",
            default_country_indeed="germany",
            prefer_remote=True,
            prefer_hybrid=True,
            min_salary_eur=85000,
            seniority="Senior",
        )
        mock_scrape.return_value = pd.DataFrame()

        asyncio.run(
            scrape_jobs_tool(
                ctx=mock_context,
                search_term="Cloud Engineer",
                location="Frankfurt",
                country_indeed="usa",
                is_remote=False,
            )
        )
        assert mock_scrape.call_args.kwargs["search_term"] == "Cloud Engineer"
        assert mock_scrape.call_args.kwargs["location"] == "Frankfurt"
        assert mock_scrape.call_args.kwargs["country_indeed"] == "usa"
        assert mock_scrape.call_args.kwargs["is_remote"] is False


class TestPreferencePrecedenceCLI:
    @patch("jobspy_mcp_server.cli.scrape_jobs")
    @patch("jobspy_mcp_server.cli.derive_runtime_defaults")
    @patch("jobspy_mcp_server.cli.load_search_preferences")
    def test_cli_uses_preferences_when_inputs_missing(self, mock_load, mock_derive, mock_scrape, capsys):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_location="Germany",
            default_country_indeed="germany",
            prefer_remote=True,
            prefer_hybrid=True,
            min_salary_eur=85000,
            seniority="Senior",
        )
        mock_scrape.return_value = pd.DataFrame()

        with patch("sys.argv", ["jobspy-search"]):
            with pytest.raises(SystemExit) as exit_info:
                cli_module.main()

        assert exit_info.value.code == 0
        assert mock_scrape.call_args.kwargs["search_term"] == "Senior Software Engineer"
        assert mock_scrape.call_args.kwargs["location"] == "Germany"
        assert mock_scrape.call_args.kwargs["country_indeed"] == "germany"
        assert mock_scrape.call_args.kwargs["is_remote"] is True

        payload = _parse_envelope(capsys.readouterr().out)
        assert payload["ok"] is True
        assert payload["jobs"] == []

    @patch("jobspy_mcp_server.cli.scrape_jobs")
    @patch("jobspy_mcp_server.cli.derive_runtime_defaults")
    @patch("jobspy_mcp_server.cli.load_search_preferences")
    def test_cli_explicit_inputs_override_preferences(self, mock_load, mock_derive, mock_scrape):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_location="Germany",
            default_country_indeed="germany",
            prefer_remote=True,
            prefer_hybrid=True,
            min_salary_eur=85000,
            seniority="Senior",
        )
        mock_scrape.return_value = pd.DataFrame()

        with patch(
            "sys.argv",
            [
                "jobspy-search",
                "Backend Engineer",
                "--location",
                "Frankfurt",
                "--country",
                "usa",
            ],
        ):
            with pytest.raises(SystemExit) as exit_info:
                cli_module.main()

        assert exit_info.value.code == 0
        assert mock_scrape.call_args.kwargs["search_term"] == "Backend Engineer"
        assert mock_scrape.call_args.kwargs["location"] == "Frankfurt"
        assert mock_scrape.call_args.kwargs["country_indeed"] == "usa"


class TestJobSpyIntegration:
    @pytest.mark.integration
    def test_real_jobspy_import(self):
        try:
            from jobspy_mcp_server.jobspy_scrapers import scrape_jobs as _scrape_jobs  # noqa: F401
        except ImportError:
            pytest.skip("Vendored JobSpy modules not importable")

    @pytest.mark.integration
    @pytest.mark.slow
    def test_real_job_search(self):
        try:
            from jobspy_mcp_server.jobspy_scrapers import scrape_jobs

            jobs_df = scrape_jobs(site_name=["indeed"], search_term="test", location="Remote", results_wanted=1, verbose=0)
            assert isinstance(jobs_df, pd.DataFrame)
        except ImportError:
            pytest.skip("Vendored JobSpy modules not importable")
        except Exception as error:
            pytest.skip(f"Real job search failed (expected): {error}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
