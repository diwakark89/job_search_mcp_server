"""
Unit tests for JobSpy MCP Server
"""

import json
import uuid

import pytest
import asyncio
from unittest.mock import Mock, patch, MagicMock
import pandas as pd

# Import the server functions
from jobspy_mcp_server.server import (
    mcp,
    scrape_jobs_tool,
    get_supported_countries,
    get_supported_sites,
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
    VALID_OUTPUT_FORMATS,
)


class TestJobSpyMCPServer:
    """Test suite for JobSpy MCP Server."""
    
    @pytest.fixture
    def mock_context(self):
        """Create a mock MCP context."""
        ctx = Mock()
        ctx.info = MagicMock()
        ctx.warning = MagicMock()
        ctx.error = MagicMock()
        ctx.report_progress = MagicMock()
        return ctx
    
    @pytest.fixture
    def sample_jobs_df(self):
        """Create sample jobs DataFrame."""
        return pd.DataFrame([
            {
                'title': 'Python Developer',
                'company': 'Tech Corp',
                'location': 'San Francisco, CA',
                'site': 'indeed',
                'job_type': 'fulltime',
                'date_posted': '2024-01-15',
                'min_amount': 80000,
                'max_amount': 120000,
                'currency': 'USD',
                'interval': 'yearly',
                'is_remote': False,
                'job_url': 'https://indeed.com/job/123',
                'description': 'We are looking for a Python developer...'
            },
            {
                'title': 'Remote Data Scientist',
                'company': 'AI Startup',
                'location': 'Remote',
                'site': 'linkedin',
                'job_type': 'fulltime',
                'date_posted': '2024-01-16',
                'min_amount': None,
                'max_amount': None,
                'currency': None,
                'interval': None,
                'is_remote': True,
                'job_url': 'https://linkedin.com/job/456',
                'description': 'Join our AI team as a data scientist...'
            }
        ])
    
    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_scrape_jobs_tool_success(self, mock_scrape_jobs, mock_context, sample_jobs_df):
        """Test successful job scraping."""
        # Setup mock
        mock_scrape_jobs.return_value = sample_jobs_df
        
        # Make context methods async
        async def async_mock(*args, **kwargs):
            pass
        
        mock_context.info.side_effect = async_mock
        mock_context.report_progress.side_effect = async_mock
        
        # Test
        result = asyncio.run(
            scrape_jobs_tool(
                search_term="python developer",
                location="San Francisco, CA",
                ctx=mock_context
            )
        )
        
        # Assertions
        assert "Found 2 jobs" in result
        assert "Python Developer" in result
        assert "Tech Corp" in result
        assert "Remote Data Scientist" in result
        assert "AI Startup" in result
        mock_context.info.assert_called()
        mock_context.report_progress.assert_called()
    
    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_scrape_jobs_tool_no_results(self, mock_scrape_jobs, mock_context):
        """Test job scraping with no results."""
        # Setup mock
        mock_scrape_jobs.return_value = pd.DataFrame()
        
        # Make context methods async
        async def async_mock(*args, **kwargs):
            pass
        
        mock_context.info.side_effect = async_mock
        mock_context.warning.side_effect = async_mock
        mock_context.report_progress.side_effect = async_mock
        
        # Test
        result = asyncio.run(
            scrape_jobs_tool(
                search_term="nonexistent job",
                ctx=mock_context
            )
        )
        
        # Assertions
        assert "No jobs found" in result
        mock_context.warning.assert_called()
    
    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_scrape_jobs_tool_error(self, mock_scrape_jobs, mock_context):
        """Test job scraping with error."""
        # Setup mock to raise exception
        mock_scrape_jobs.side_effect = Exception("Network error")
        
        # Make context methods async
        async def async_mock(*args, **kwargs):
            pass
        
        mock_context.info.side_effect = async_mock
        mock_context.report_progress.side_effect = async_mock
        mock_context.error.side_effect = async_mock
        
        # Test
        result = asyncio.run(
            scrape_jobs_tool(
                search_term="python developer",
                ctx=mock_context
            )
        )
        
        # Assertions
        assert "Error scraping jobs" in result
        assert "Network error" in result
        mock_context.error.assert_called()
    
    def test_scrape_jobs_tool_invalid_sites(self, mock_context):
        """Test job scraping with invalid site names."""
        # Make context methods async
        async def async_mock(*args, **kwargs):
            pass
        
        mock_context.info.side_effect = async_mock
        
        # Test
        result = asyncio.run(
            scrape_jobs_tool(
                search_term="python developer",
                site_name=["invalid_site", "another_invalid"],
                ctx=mock_context
            )
        )
        
        # Assertions
        assert "Invalid site names" in result
        assert "invalid_site" in result
    
    def test_get_supported_countries(self):
        """Test getting supported countries."""
        result = get_supported_countries()
        
        # Assertions
        assert "Supported Countries" in result
        assert "USA" in result
        assert "CANADA" in result
        assert "UK" in result
        assert "Popular Options" in result
    
    def test_get_supported_sites(self):
        """Test getting supported sites."""
        result = get_supported_sites()
        
        # Assertions
        assert "Supported Job Board Sites" in result
        assert "linkedin" in result
        assert "indeed" in result
        assert "glassdoor" in result
        assert "stepstone" in result
        assert "xing" in result
        assert "Usage Tips" in result
    
    def test_job_search_tips(self):
        """Test getting job search tips."""
        from jobspy_mcp_server.server import get_job_search_tips
        
        result = get_job_search_tips()
        
        # Assertions
        assert "JobSpy Job Search Tips" in result
        assert "Search Term Optimization" in result
        assert "Location Strategies" in result
        assert "Performance Tips" in result
        assert "Sample Search Strategies" in result


class TestJobSpyIntegration:
    """Integration tests that require JobSpy."""
    
    @pytest.mark.integration
    def test_real_jobspy_import(self):
        """Test that JobSpy can be imported."""
        try:
            from jobspy_mcp_server.jobspy_scrapers import scrape_jobs
            from jobspy_mcp_server.jobspy_scrapers.model import Site, Country, JobType
            from jobspy_mcp_server.jobspy_scrapers.stepstone import StepstoneScraper
            from jobspy_mcp_server.jobspy_scrapers.xing import XingScraper
            assert True
        except ImportError:
            pytest.skip("Vendored JobSpy modules not importable")
    
    @pytest.mark.integration 
    @pytest.mark.slow
    def test_real_job_search(self):
        """Test a real job search (slow test)."""
        try:
            from jobspy_mcp_server.jobspy_scrapers import scrape_jobs
            
            # Very minimal search
            jobs_df = scrape_jobs(
                site_name=["indeed"],
                search_term="test",
                location="Remote",
                results_wanted=1,
                verbose=0
            )
            
            # Should return DataFrame (even if empty)
            assert isinstance(jobs_df, pd.DataFrame)
            
        except ImportError:
            pytest.skip("Vendored JobSpy modules not importable")
        except Exception as e:
            # Real API calls can fail for various reasons
            pytest.skip(f"Real job search failed (expected): {e}")


def test_server_structure():
    """Test that server has expected structure."""
    from jobspy_mcp_server.server import mcp
    
    # Check that FastMCP instance exists
    assert mcp is not None
    assert hasattr(mcp, 'run')


class TestInputGuardrails:
    """Tests for ADR-001 input guardrails and bounded execution."""

    @pytest.fixture
    def mock_context(self):
        ctx = Mock()
        async def async_noop(*args, **kwargs):
            pass
        ctx.info = MagicMock(side_effect=async_noop)
        ctx.warning = MagicMock(side_effect=async_noop)
        ctx.error = MagicMock(side_effect=async_noop)
        ctx.report_progress = MagicMock(side_effect=async_noop)
        return ctx

    # -- results_wanted clamping --

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_results_wanted_clamped_to_min(self, mock_scrape, mock_context):
        """results_wanted below minimum is clamped."""
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, results_wanted=0))
        mock_scrape.assert_called_once()
        assert mock_scrape.call_args.kwargs["results_wanted"] == RESULTS_WANTED_MIN

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_results_wanted_clamped_to_max(self, mock_scrape, mock_context):
        """results_wanted above maximum is clamped."""
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, results_wanted=50))
        mock_scrape.assert_called_once()
        assert mock_scrape.call_args.kwargs["results_wanted"] == RESULTS_WANTED_MAX

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_results_wanted_within_range_unchanged(self, mock_scrape, mock_context):
        """results_wanted within range passes through unchanged."""
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, results_wanted=RESULTS_WANTED_DEFAULT))
        assert mock_scrape.call_args.kwargs["results_wanted"] == RESULTS_WANTED_DEFAULT

    # -- hours_old clamping --

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_hours_old_clamped_to_min(self, mock_scrape, mock_context):
        """hours_old below minimum is clamped."""
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, hours_old=0))
        assert mock_scrape.call_args.kwargs["hours_old"] == HOURS_OLD_MIN

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_hours_old_clamped_to_max(self, mock_scrape, mock_context):
        """hours_old above maximum is clamped."""
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, hours_old=200))
        assert mock_scrape.call_args.kwargs["hours_old"] == HOURS_OLD_MAX

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_hours_old_default_is_24(self, mock_scrape, mock_context):
        """Default hours_old when not specified."""
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context))
        assert mock_scrape.call_args.kwargs["hours_old"] == HOURS_OLD_DEFAULT

    # -- distance clamping --

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_distance_clamped_to_min(self, mock_scrape, mock_context):
        """distance below minimum is clamped."""
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, distance=0))
        assert mock_scrape.call_args.kwargs["distance"] == DISTANCE_MIN

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_distance_clamped_to_max(self, mock_scrape, mock_context):
        """distance above maximum is clamped."""
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, distance=500))
        assert mock_scrape.call_args.kwargs["distance"] == DISTANCE_MAX

    # -- offset clamping --

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_offset_clamped_to_min(self, mock_scrape, mock_context):
        """offset below minimum is clamped."""
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, offset=-1))
        assert mock_scrape.call_args.kwargs["offset"] == OFFSET_MIN

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_offset_clamped_to_max(self, mock_scrape, mock_context):
        """offset above maximum is clamped."""
        mock_scrape.return_value = pd.DataFrame()
        asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, offset=5000))
        assert mock_scrape.call_args.kwargs["offset"] == OFFSET_MAX

    # -- site_name count validation --

    def test_site_name_empty_rejected(self, mock_context):
        """Empty site list is rejected."""
        result = asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context, site_name=[]))
        assert "At least 1 site" in result

    def test_site_name_too_many_rejected(self, mock_context):
        """More than SITES_MAX sites is rejected."""
        result = asyncio.run(
            scrape_jobs_tool(
                search_term="test",
                ctx=mock_context,
                site_name=["linkedin", "indeed", "google", "glassdoor"],
            )
        )
        assert f"Maximum {SITES_MAX} sites" in result

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_site_name_three_allowed(self, mock_scrape, mock_context):
        """Exactly 3 sites is allowed."""
        mock_scrape.return_value = pd.DataFrame()
        result = asyncio.run(
            scrape_jobs_tool(
                search_term="test",
                ctx=mock_context,
                site_name=["linkedin", "indeed", "google"],
            )
        )
        assert f"Maximum {SITES_MAX} sites" not in result
        mock_scrape.assert_called_once()

    # -- defaults pass without error --

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_defaults_pass_validation(self, mock_scrape, mock_context):
        """Calling with all defaults does not error."""
        mock_scrape.return_value = pd.DataFrame()
        result = asyncio.run(scrape_jobs_tool(search_term="test", ctx=mock_context))
        assert "Error" not in result


class TestJsonOutputFormat:
    """Tests for the JSON output format feature."""

    JSON_KEYS = {
        "id", "company_name", "role_title", "description", "job_url",
        "status", "language", "match_score", "prep_notes",
        "source_platform", "filter_reason", "created_at", "modified_at",
        "is_deleted",
    }

    @pytest.fixture
    def mock_context(self):
        ctx = Mock()
        async def async_noop(*args, **kwargs):
            pass
        ctx.info = MagicMock(side_effect=async_noop)
        ctx.warning = MagicMock(side_effect=async_noop)
        ctx.error = MagicMock(side_effect=async_noop)
        ctx.report_progress = MagicMock(side_effect=async_noop)
        return ctx

    @pytest.fixture
    def sample_jobs_df(self):
        return pd.DataFrame([
            {
                'title': 'Senior Android Engineer',
                'company': 'Acme Corp',
                'location': 'San Francisco, CA',
                'site': 'linkedin',
                'job_type': 'fulltime',
                'date_posted': '2026-04-01',
                'min_amount': 150000,
                'max_amount': 200000,
                'currency': 'USD',
                'interval': 'yearly',
                'is_remote': False,
                'job_url': 'https://www.linkedin.com/jobs/view/1234567890',
                'description': 'We are looking for an experienced Android engineer to join our team...',
            },
            {
                'title': 'Data Scientist',
                'company': 'AI Startup',
                'location': 'Remote',
                'site': 'indeed',
                'job_type': 'fulltime',
                'date_posted': '2026-04-02',
                'min_amount': None,
                'max_amount': None,
                'currency': None,
                'interval': None,
                'is_remote': True,
                'job_url': 'https://indeed.com/job/456',
                'description': 'Join our AI team as a data scientist...',
            },
        ])

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_json_format_returns_valid_json(self, mock_scrape, mock_context, sample_jobs_df):
        """JSON output format returns parseable JSON array."""
        mock_scrape.return_value = sample_jobs_df
        result = asyncio.run(
            scrape_jobs_tool(search_term="android", ctx=mock_context, output_format="json")
        )
        parsed = json.loads(result)
        assert isinstance(parsed, list)
        assert len(parsed) == 2

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_json_format_contains_all_keys(self, mock_scrape, mock_context, sample_jobs_df):
        """Each JSON object contains all 14 required keys."""
        mock_scrape.return_value = sample_jobs_df
        result = asyncio.run(
            scrape_jobs_tool(search_term="android", ctx=mock_context, output_format="json")
        )
        for job in json.loads(result):
            assert set(job.keys()) == self.JSON_KEYS

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_json_format_id_is_uuid(self, mock_scrape, mock_context, sample_jobs_df):
        """Each job id is a valid UUID v4 string."""
        mock_scrape.return_value = sample_jobs_df
        result = asyncio.run(
            scrape_jobs_tool(search_term="android", ctx=mock_context, output_format="json")
        )
        for job in json.loads(result):
            parsed_uuid = uuid.UUID(job["id"])
            assert parsed_uuid.version == 4

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_json_format_maps_scraped_fields(self, mock_scrape, mock_context, sample_jobs_df):
        """Scraped fields are correctly mapped to JSON keys."""
        mock_scrape.return_value = sample_jobs_df
        result = asyncio.run(
            scrape_jobs_tool(search_term="android", ctx=mock_context, output_format="json")
        )
        jobs = json.loads(result)
        assert jobs[0]["company_name"] == "Acme Corp"
        assert jobs[0]["role_title"] == "Senior Android Engineer"
        assert jobs[0]["job_url"] == "https://www.linkedin.com/jobs/view/1234567890"
        assert jobs[0]["source_platform"] == "linkedin"
        assert "experienced Android engineer" in jobs[0]["description"]

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_json_format_placeholder_fields(self, mock_scrape, mock_context, sample_jobs_df):
        """Non-scraped placeholder fields have correct defaults."""
        mock_scrape.return_value = sample_jobs_df
        result = asyncio.run(
            scrape_jobs_tool(search_term="android", ctx=mock_context, output_format="json")
        )
        job = json.loads(result)[0]
        assert job["status"] == "Saved"
        assert job["language"] == "English"
        assert job["match_score"] is None
        assert job["prep_notes"] is None
        assert job["filter_reason"] is None
        assert job["is_deleted"] is False

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_json_format_timestamps_are_iso(self, mock_scrape, mock_context, sample_jobs_df):
        """created_at and modified_at are valid ISO 8601 timestamps."""
        mock_scrape.return_value = sample_jobs_df
        result = asyncio.run(
            scrape_jobs_tool(search_term="android", ctx=mock_context, output_format="json")
        )
        from datetime import datetime
        job = json.loads(result)[0]
        # Should parse without error
        datetime.fromisoformat(job["created_at"])
        datetime.fromisoformat(job["modified_at"])

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_json_format_description_not_truncated(self, mock_scrape, mock_context):
        """JSON format returns full description, not truncated to 300 chars."""
        long_desc = "A" * 500
        df = pd.DataFrame([{
            'title': 'Test', 'company': 'Test Co', 'location': 'NYC',
            'site': 'indeed', 'job_url': 'https://example.com',
            'description': long_desc, 'is_remote': False,
        }])
        mock_scrape.return_value = df
        result = asyncio.run(
            scrape_jobs_tool(search_term="test", ctx=mock_context, output_format="json")
        )
        job = json.loads(result)[0]
        assert len(job["description"]) == 500

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_json_format_empty_results(self, mock_scrape, mock_context):
        """Empty results with JSON format returns 'No jobs found' message."""
        mock_scrape.return_value = pd.DataFrame()
        result = asyncio.run(
            scrape_jobs_tool(search_term="nope", ctx=mock_context, output_format="json")
        )
        assert "No jobs found" in result

    def test_invalid_output_format_rejected(self, mock_context):
        """Invalid output_format returns an error."""
        result = asyncio.run(
            scrape_jobs_tool(search_term="test", ctx=mock_context, output_format="xml")
        )
        assert "Invalid output_format" in result

    @patch('jobspy_mcp_server.server.scrape_jobs')
    def test_default_format_is_markdown(self, mock_scrape, mock_context, sample_jobs_df):
        """Default output_format returns markdown, not JSON."""
        mock_scrape.return_value = sample_jobs_df
        result = asyncio.run(
            scrape_jobs_tool(search_term="android", ctx=mock_context)
        )
        # Markdown output contains emoji header, not JSON
        assert "Found 2 jobs" in result
        assert result.strip()[0] != "["


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
