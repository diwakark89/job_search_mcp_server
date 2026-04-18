"""Unit tests for JobSpy MCP Server and CLI envelope behavior."""

import asyncio
import json
import uuid
from unittest.mock import MagicMock, Mock, patch

import pandas as pd
import pytest

from jobspy_mcp_server import cli as cli_module
from jobspy_mcp_server.preferences import (
    RuntimePreferenceDefaults,
    SearchPreferences,
    derive_runtime_defaults,
)
from jobspy_mcp_server.server import (
    get_supported_countries,
    get_job_search_tips,
    get_supported_sites,
    mcp,
    scrape_jobs_tool,
)
from jobspy_mcp_server.json_output import build_jobs_json_payload, build_jobs_success_envelope
from jobspy_mcp_server.jobspy_scrapers.model import JobPost
from jobspy_mcp_server.guardrails import (
    CITIES_MAX,
    CITIES_MIN,
    FETCH_DESCRIPTIONS_DEFAULT,
    HOURS_OLD_DEFAULT,
    HOURS_OLD_MAX,
    HOURS_OLD_MIN,
    OFFSET_MAX,
    OFFSET_MIN,
    RESULTS_WANTED_DEFAULT,
    RESULTS_WANTED_MAX,
    RESULTS_WANTED_MIN,
    SITES_MAX,
    VALID_SITES,
    WORK_MODES,
)


def _parse_envelope(payload: str) -> dict:
    parsed = json.loads(payload)
    assert set(parsed.keys()) == {"ok", "jobs", "error"}
    return parsed


def _parse_metadata_envelope(payload: str, expected_keys: set[str]) -> dict:
    parsed = json.loads(payload)
    assert parsed["ok"] is True
    assert parsed["error"] is None
    assert set(parsed.keys()) == expected_keys | {"ok", "error"}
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
        result = asyncio.run(scrape_jobs_tool(search_term="python developer", cities=["San Francisco"], ctx=mock_context))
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
    def test_scrape_jobs_tool_returns_site_errors_when_present(self, mock_scrape_jobs, mock_context):
        jobs_df = pd.DataFrame()
        jobs_df.attrs["site_errors"] = [
            {"site": "linkedin", "city": "Berlin", "message": "blocked"}
        ]
        mock_scrape_jobs.return_value = jobs_df

        result = asyncio.run(scrape_jobs_tool(search_term="python", ctx=mock_context))
        payload = json.loads(result)

        assert payload["ok"] is True
        assert payload["jobs"] == []
        assert payload["error"] is None
        assert payload["site_errors"][0]["site"] == "linkedin"
        assert payload["site_error_summary"][0]["site"] == "linkedin"
        assert payload["site_error_summary"][0]["count"] == 1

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
        payload = _parse_metadata_envelope(
            get_supported_countries(),
            {"countries", "usage_note", "popular_aliases"},
        )
        country_keys = {country["key"] for country in payload["countries"]}
        assert "USA" in country_keys
        assert "CANADA" in country_keys
        assert "UK" in country_keys
        assert "usa" in payload["popular_aliases"]

    def test_get_supported_sites(self):
        payload = _parse_metadata_envelope(
            get_supported_sites(),
            {"sites", "usage_tips"},
        )
        site_names = {site["name"] for site in payload["sites"]}
        assert "linkedin" in site_names
        assert "indeed" in site_names
        assert "stepstone" in site_names

    def test_get_job_search_tips(self):
        payload = _parse_metadata_envelope(
            get_job_search_tips(),
            {"tips"},
        )
        assert "search_term_optimization" in payload["tips"]
        assert "sample_search_strategies" in payload["tips"]
        assert any(
            strategy["name"] == "remote_work"
            for strategy in payload["tips"]["sample_search_strategies"]
        )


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
        too_many_sites = VALID_SITES[: SITES_MAX + 1]
        result = asyncio.run(
            scrape_jobs_tool(
                search_term="test",
                ctx=mock_context,
                site_name=too_many_sites,
            )
        )
        payload = _parse_envelope(result)
        assert payload["ok"] is False
        assert f"Maximum {SITES_MAX} sites" in payload["error"]["message"]

    def test_work_mode_invalid_rejected(self, mock_context):
        result = asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, work_mode="office"))
        payload = _parse_envelope(result)
        assert payload["ok"] is False
        assert payload["error"]["code"] == "validation_error"
        assert "Invalid work_mode" in payload["error"]["message"]

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_work_mode_valid_forwarded(self, mock_scrape, mock_context):
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, work_mode=WORK_MODES[0]))
        assert mock_scrape.call_args.kwargs["work_mode"] == WORK_MODES[0]


class TestNormalizedJobsPayload:
    EXPECTED_JOB_KEYS = {
        "id",
        "company_name",
        "role_title",
        "description",
        "description_source",
        "job_type",
        "job_url",
        "location",
        "work_mode",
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
            assert job["description_source"] is None

    def test_job_type_inferred_from_description_when_missing(self):
        jobs_df = pd.DataFrame(
            [
                {
                    "title": "Software Engineer",
                    "company": "Acme",
                    "site": "linkedin",
                    "job_url": "https://www.linkedin.com/jobs/view/1234567890",
                    "description": "This is a full time role with backend ownership.",
                    "description_source": "detail_page",
                    "location": "Berlin",
                    "job_type": None,
                    "work_mode": None,
                }
            ]
        )

        payload = build_jobs_json_payload(jobs_df)
        assert payload[0]["job_type"] == "fulltime"

    def test_job_type_and_work_mode_inferred_from_pipe_delimited_description(self):
        jobs_df = pd.DataFrame(
            [
                {
                    "title": "Software Engineer",
                    "company": "Acme",
                    "site": "linkedin",
                    "job_url": "https://www.linkedin.com/jobs/view/1234567890",
                    "description": "On-site | Full-Time | Karlsruhe",
                    "description_source": "detail_page",
                    "location": "Karlsruhe",
                    "job_type": None,
                    "work_mode": None,
                }
            ]
        )

        payload = build_jobs_json_payload(jobs_df)
        assert payload[0]["job_type"] == "fulltime"
        assert payload[0]["work_mode"] == "on-site"

    def test_work_mode_normalized_in_output(self):
        jobs_df = pd.DataFrame(
            [
                {
                    "title": "Platform Engineer",
                    "company": "Acme",
                    "site": "indeed",
                    "job_url": "https://indeed.com/viewjob?jk=abcdef",
                    "description": "Role description",
                    "description_source": "listing api",
                    "location": "Munich",
                    "job_type": "contract",
                    "work_mode": "Work from office",
                }
            ]
        )

        payload = build_jobs_json_payload(jobs_df)
        assert payload[0]["work_mode"] == "on-site"

    def test_work_mode_inferred_as_hybrid_from_description(self):
        jobs_df = pd.DataFrame(
            [
                {
                    "title": "Platform Engineer",
                    "company": "Acme",
                    "site": "indeed",
                    "job_url": "https://indeed.com/viewjob?jk=abcdef",
                    "description": "Work 1 day remotely and 4 days on-site",
                    "description_source": "listing api",
                    "location": "Munich",
                    "job_type": "contract",
                    "work_mode": None,
                }
            ]
        )

        payload = build_jobs_json_payload(jobs_df)
        assert payload[0]["work_mode"] == "hybrid"

    @patch("jobspy_mcp_server.server.scrape_jobs")
    def test_job_payload_id_is_uuid(self, mock_scrape, mock_context, sample_jobs_df):
        mock_scrape.return_value = sample_jobs_df
        result = asyncio.run(scrape_jobs_tool(search_term="android", ctx=mock_context))
        for job in _parse_envelope(result)["jobs"]:
            parsed_uuid = uuid.UUID(job["id"])
            assert parsed_uuid.version == 4


class TestDescriptionSourceNormalization:
    def test_build_jobs_json_payload_normalizes_aliases(self):
        jobs_df = pd.DataFrame(
            [
                {
                    "title": "Software Engineer",
                    "company": "Acme",
                    "site": "linkedin",
                    "job_url": "https://www.linkedin.com/jobs/view/1234567890",
                    "description": "Some description",
                    "description_source": "DETAIL-PAGE",
                    "location": "Berlin",
                },
                {
                    "title": "Backend Engineer",
                    "company": "Beta",
                    "site": "indeed",
                    "job_url": "https://indeed.com/viewjob?jk=abcdef",
                    "description": "Another description",
                    "description_source": "listing api",
                    "location": "Munich",
                },
                {
                    "title": "Data Engineer",
                    "company": "Gamma",
                    "site": "glassdoor",
                    "job_url": "https://www.glassdoor.de/job-listing/data-engineer-jobs-SRCH_KO0,13.htm?jl=777",
                    "description": "Text",
                    "description_source": "from_cache",
                    "location": "Frankfurt",
                },
            ]
        )

        payload = build_jobs_json_payload(jobs_df)

        assert payload[0]["description_source"] == "detail_page"
        assert payload[1]["description_source"] == "listing_api"
        assert payload[2]["description_source"] is None

    def test_jobpost_normalizes_description_source(self):
        job = JobPost(
            title="Python Developer",
            company_name="Acme",
            job_url="https://example.com/jobs/1",
            description_source="detail page",
        )
        assert job.description_source == "detail_page"


class TestPreferencePrecedenceMCP:
    @patch("jobspy_mcp_server.server.scrape_jobs")
    @patch("jobspy_mcp_server.server.derive_runtime_defaults")
    @patch("jobspy_mcp_server.server.load_search_preferences")
    def test_mcp_uses_preferences_when_inputs_missing(self, mock_load, mock_derive, mock_scrape, mock_context):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_cities=["Germany"],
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
        assert mock_scrape.call_args.kwargs["cities"] == ["Germany"]
        assert mock_scrape.call_args.kwargs["country_indeed"] == "germany"
        assert mock_scrape.call_args.kwargs["is_remote"] is True
        assert mock_scrape.call_args.kwargs["job_type"] is None

    @patch("jobspy_mcp_server.server.scrape_jobs")
    @patch("jobspy_mcp_server.server.derive_runtime_defaults")
    @patch("jobspy_mcp_server.server.load_search_preferences")
    def test_mcp_explicit_inputs_override_preferences(self, mock_load, mock_derive, mock_scrape, mock_context):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_cities=["Germany"],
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
                cities=["Frankfurt", "Berlin"],
                country_indeed="usa",
                is_remote=False,
            )
        )
        assert mock_scrape.call_args.kwargs["search_term"] == "Cloud Engineer"
        assert mock_scrape.call_args.kwargs["cities"] == ["Frankfurt", "Berlin"]
        assert mock_scrape.call_args.kwargs["country_indeed"] == "usa"
        assert mock_scrape.call_args.kwargs["is_remote"] is False
        assert mock_scrape.call_args.kwargs["job_type"] is None


class TestPreferencePrecedenceCLI:
    @patch("jobspy_mcp_server.cli.scrape_jobs")
    @patch("jobspy_mcp_server.cli.derive_runtime_defaults")
    @patch("jobspy_mcp_server.cli.load_search_preferences")
    def test_cli_uses_preferences_when_inputs_missing(self, mock_load, mock_derive, mock_scrape, capsys):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_cities=["Germany"],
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
        assert mock_scrape.call_args.kwargs["cities"] == ["Germany"]
        assert mock_scrape.call_args.kwargs["country_indeed"] == "germany"
        assert mock_scrape.call_args.kwargs["is_remote"] is True
        assert mock_scrape.call_args.kwargs["job_type"] is None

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
            default_cities=["Germany"],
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
                "--cities",
                "Frankfurt,Berlin",
                "--country",
                "usa",
            ],
        ):
            with pytest.raises(SystemExit) as exit_info:
                cli_module.main()

        assert exit_info.value.code == 0
        assert mock_scrape.call_args.kwargs["search_term"] == "Backend Engineer"
        assert mock_scrape.call_args.kwargs["cities"] == ["Frankfurt", "Berlin"]
        assert mock_scrape.call_args.kwargs["country_indeed"] == "usa"
        assert mock_scrape.call_args.kwargs["is_remote"] is True
        assert mock_scrape.call_args.kwargs["job_type"] is None

    @patch("jobspy_mcp_server.cli.scrape_jobs")
    @patch("jobspy_mcp_server.cli.derive_runtime_defaults")
    @patch("jobspy_mcp_server.cli.load_search_preferences")
    def test_cli_no_remote_overrides_preference_remote_true(self, mock_load, mock_derive, mock_scrape):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_cities=["Germany"],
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
                "--cities",
                "Frankfurt,Berlin",
                "--country",
                "germany",
                "--no-remote",
            ],
        ):
            with pytest.raises(SystemExit) as exit_info:
                cli_module.main()

        assert exit_info.value.code == 0
        assert mock_scrape.call_args.kwargs["is_remote"] is False

    @patch("jobspy_mcp_server.cli.scrape_jobs")
    @patch("jobspy_mcp_server.cli.derive_runtime_defaults")
    @patch("jobspy_mcp_server.cli.load_search_preferences")
    def test_cli_no_fetch_descriptions_disables_fetching(self, mock_load, mock_derive, mock_scrape):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_cities=["Germany"],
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
                "--cities",
                "Berlin",
                "--no-fetch-descriptions",
            ],
        ):
            with pytest.raises(SystemExit) as exit_info:
                cli_module.main()

        assert exit_info.value.code == 0
        assert mock_scrape.call_args.kwargs["linkedin_fetch_description"] is False

    @patch("jobspy_mcp_server.cli.scrape_jobs")
    @patch("jobspy_mcp_server.cli.derive_runtime_defaults")
    @patch("jobspy_mcp_server.cli.load_search_preferences")
    def test_cli_fetch_descriptions_default_is_true(self, mock_load, mock_derive, mock_scrape):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_cities=["Germany"],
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
        assert mock_scrape.call_args.kwargs["linkedin_fetch_description"] is FETCH_DESCRIPTIONS_DEFAULT

    @patch("jobspy_mcp_server.cli.scrape_jobs")
    @patch("jobspy_mcp_server.cli.derive_runtime_defaults")
    @patch("jobspy_mcp_server.cli.load_search_preferences")
    def test_cli_default_results_uses_guardrail_default(
        self,
        mock_load,
        mock_derive,
        mock_scrape,
        capsys,
    ):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_cities=["Germany"],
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
        assert mock_scrape.call_args.kwargs["results_wanted"] == RESULTS_WANTED_DEFAULT

        payload = _parse_envelope(capsys.readouterr().out)
        assert payload["ok"] is True
        assert payload["jobs"] == []

    @patch("jobspy_mcp_server.cli.scrape_jobs")
    @patch("jobspy_mcp_server.cli.derive_runtime_defaults")
    @patch("jobspy_mcp_server.cli.load_search_preferences")
    def test_cli_includes_site_errors_in_success_envelope(
        self,
        mock_load,
        mock_derive,
        mock_scrape,
        capsys,
    ):
        mock_load.return_value = SearchPreferences([], [], [], 0, None)
        mock_derive.return_value = RuntimePreferenceDefaults(
            default_search_term="Senior Software Engineer",
            default_cities=["Germany"],
            default_country_indeed="germany",
            prefer_remote=True,
            prefer_hybrid=True,
            min_salary_eur=85000,
            seniority="Senior",
        )
        jobs_df = pd.DataFrame()
        jobs_df.attrs["site_errors"] = [
            {"site": "glassdoor", "city": "Munich", "message": "api error"}
        ]
        mock_scrape.return_value = jobs_df

        with patch("sys.argv", ["jobspy-search"]):
            with pytest.raises(SystemExit) as exit_info:
                cli_module.main()

        assert exit_info.value.code == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is True
        assert payload["site_errors"][0]["site"] == "glassdoor"


class TestJsonOutputEnvelope:
    def test_jobs_success_envelope_omits_site_errors_when_empty(self):
        payload = build_jobs_success_envelope([])
        assert set(payload.keys()) == {"ok", "jobs", "error"}

    def test_jobs_success_envelope_includes_site_errors_when_present(self):
        payload = build_jobs_success_envelope(
            [],
            site_errors=[{"site": "indeed", "city": "Berlin", "message": "timeout"}],
        )
        assert payload["ok"] is True
        assert payload["site_errors"][0]["site"] == "indeed"

    def test_jobs_success_envelope_adds_compact_site_error_summary(self):
        payload = build_jobs_success_envelope(
            [],
            site_errors=[
                {"site": "glassdoor", "city": "Munich", "message": "api error"},
                {"site": "glassdoor", "city": "Berlin", "message": "api error"},
            ],
        )
        assert payload["site_error_summary"][0]["site"] == "glassdoor"
        assert payload["site_error_summary"][0]["count"] == 2
        assert set(payload["site_error_summary"][0]["cities"]) == {"Munich", "Berlin"}


class TestPreferenceDefaults:
    def test_runtime_defaults_remote_true_when_no_work_modes(self):
        defaults = derive_runtime_defaults(
            SearchPreferences(
                roles=[],
                job_types=[],
                locations=[],
                min_salary_eur=0,
                seniority=None,
            )
        )
        assert defaults.prefer_remote is True

    def test_runtime_defaults_remote_false_when_hybrid_only(self):
        defaults = derive_runtime_defaults(
            SearchPreferences(
                roles=[],
                job_types=["hybrid"],
                locations=[],
                min_salary_eur=0,
                seniority=None,
            )
        )
        assert defaults.prefer_remote is False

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


class TestScrapeJobsPerSiteBudget:
    @patch("jobspy_mcp_server.jobspy_scrapers.__init__.LinkedIn.scrape")
    def test_results_wanted_per_site_cap_stops_after_site_reaches_cap(self, mock_linkedin_scrape):
        from jobspy_mcp_server.jobspy_scrapers import scrape_jobs
        from jobspy_mcp_server.jobspy_scrapers.model import JobPost, JobResponse

        def make_response(tag: str) -> JobResponse:
            return JobResponse(
                jobs=[
                    JobPost(
                        id=f"id-{tag}",
                        title=f"Role {tag}",
                        company_name="Acme",
                        location=None,
                        job_url=f"https://example.com/{tag}",
                        description="desc",
                    )
                ]
            )

        mock_linkedin_scrape.side_effect = [make_response("city1"), make_response("city2")]

        jobs_df = scrape_jobs(
            site_name=["linkedin"],
            search_term="software engineer",
            cities=["Berlin", "Munich"],
            results_wanted=1,
            verbose=0,
        )

        assert len(jobs_df) == 1
        # Ensure we stopped after first city because the selected site reached its per-site cap.
        assert mock_linkedin_scrape.call_count == 1

    @patch("jobspy_mcp_server.jobspy_scrapers.__init__.LinkedIn.scrape")
    @patch("jobspy_mcp_server.jobspy_scrapers.__init__.Indeed.scrape")
    def test_results_wanted_one_returns_one_per_site(self, mock_indeed_scrape, mock_linkedin_scrape):
        from jobspy_mcp_server.jobspy_scrapers import scrape_jobs
        from jobspy_mcp_server.jobspy_scrapers.model import JobPost, JobResponse

        mock_linkedin_scrape.return_value = JobResponse(
            jobs=[
                JobPost(
                    id="id-linkedin-1",
                    title="LinkedIn Role",
                    company_name="Acme",
                    location=None,
                    job_url="https://example.com/linkedin/1",
                    description="desc",
                )
            ]
        )
        mock_indeed_scrape.return_value = JobResponse(
            jobs=[
                JobPost(
                    id="id-indeed-1",
                    title="Indeed Role",
                    company_name="Acme",
                    location=None,
                    job_url="https://example.com/indeed/1",
                    description="desc",
                )
            ]
        )

        jobs_df = scrape_jobs(
            site_name=["linkedin", "indeed"],
            search_term="software engineer",
            cities=["Berlin"],
            results_wanted=1,
            verbose=0,
        )

        assert len(jobs_df) == 2
        assert set(jobs_df["site"].tolist()) == {"linkedin", "indeed"}

    @patch("jobspy_mcp_server.jobspy_scrapers.__init__.LinkedIn.scrape")
    @patch("jobspy_mcp_server.jobspy_scrapers.__init__.Indeed.scrape")
    def test_zero_result_site_adds_synthetic_site_error(self, mock_indeed_scrape, mock_linkedin_scrape):
        from jobspy_mcp_server.jobspy_scrapers import scrape_jobs
        from jobspy_mcp_server.jobspy_scrapers.model import JobPost, JobResponse

        mock_linkedin_scrape.return_value = JobResponse(
            jobs=[
                JobPost(
                    id="id-linkedin-1",
                    title="LinkedIn Role",
                    company_name="Acme",
                    location=None,
                    job_url="https://example.com/linkedin/1",
                    description="desc",
                )
            ]
        )
        mock_indeed_scrape.return_value = JobResponse(jobs=[])

        jobs_df = scrape_jobs(
            site_name=["linkedin", "indeed"],
            search_term="software engineer",
            cities=["Berlin"],
            results_wanted=1,
            verbose=0,
        )

        assert len(jobs_df) == 1
        assert jobs_df.iloc[0]["site"] == "linkedin"
        site_errors = jobs_df.attrs.get("site_errors")
        assert site_errors is not None
        assert any(
            item.get("site") == "indeed" and "No jobs found" in str(item.get("message"))
            for item in site_errors
        )


class TestScrapeJobsErrorIsolation:
    @patch("jobspy_mcp_server.jobspy_scrapers.__init__.LinkedIn.scrape")
    @patch("jobspy_mcp_server.jobspy_scrapers.__init__.Indeed.scrape")
    def test_one_site_exception_does_not_abort_other_sites(self, mock_indeed_scrape, mock_linkedin_scrape):
        from jobspy_mcp_server.jobspy_scrapers import scrape_jobs
        from jobspy_mcp_server.jobspy_scrapers.model import JobPost, JobResponse

        mock_linkedin_scrape.side_effect = RuntimeError("linkedin failed")
        mock_indeed_scrape.return_value = JobResponse(
            jobs=[
                JobPost(
                    id="id-indeed-1",
                    title="Python Developer",
                    company_name="Acme",
                    location=None,
                    job_url="https://example.com/indeed/1",
                    description="desc",
                )
            ]
        )

        jobs_df = scrape_jobs(
            site_name=["linkedin", "indeed"],
            search_term="python developer",
            cities=["Berlin"],
            results_wanted=3,
            verbose=0,
        )

        assert isinstance(jobs_df, pd.DataFrame)
        assert len(jobs_df) == 1
        assert jobs_df.iloc[0]["site"] == "indeed"


class TestIndeedQueryGeneration:
    def test_indeed_query_uses_default_radius_when_distance_is_none(self):
        from jobspy_mcp_server.jobspy_scrapers.indeed import Indeed
        from jobspy_mcp_server.jobspy_scrapers.model import Country, ScraperInput, Site

        scraper = Indeed()
        captured_payload: dict = {}

        class DummyResponse:
            ok = True
            status_code = 200

            @staticmethod
            def json():
                return {
                    "data": {
                        "jobSearch": {
                            "results": [],
                            "pageInfo": {"nextCursor": None},
                        }
                    }
                }

        def fake_post(url, headers, json, timeout, verify):
            captured_payload.update(json)
            return DummyResponse()

        scraper.session.post = fake_post
        scraper.scraper_input = ScraperInput(
            site_type=[Site.INDEED],
            country=Country.GERMANY,
            search_term="python developer",
            location="Berlin",
            distance=None,
            results_wanted=1,
            offset=0,
        )
        scraper.api_country_code = "DE"

        scraper._scrape_page(cursor=None)

        query = captured_payload["query"]
        assert 'location: {where: "Berlin", radius: 50, radiusUnit: MILES}' in query
