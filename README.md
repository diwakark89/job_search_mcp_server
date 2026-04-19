# JobSpy MCP Server

A self-contained [MCP (Model Context Protocol)](https://modelcontextprotocol.io) server
that exposes multi-site job scraping as AI-callable tools.
Connect it to any MCP-compatible client (Claude Desktop, Cursor, custom agents) and search
millions of job listings across LinkedIn, Indeed, Glassdoor, ZipRecruiter, Google Jobs,
and regional boards — all through natural language or structured tool calls.

The scraper implementation is vendored directly in this repository; no external `python-jobspy` package is required.

---

## Features

- **4 MCP tools** — `scrape_jobs_tool`, `get_supported_countries`, `get_supported_sites`, `get_job_search_tips`
- **13 job boards** — LinkedIn, Indeed, Glassdoor, ZipRecruiter, Google Jobs, Bayt (Middle East), Naukri (India), Stepstone (Germany/DACH), Xing (Germany), Berlin Startup Jobs, Welcome to the Jungle, EU-Startups, join.com
- **Normalized output schema** — `id`, `company_name`, `role_title`, `description`, `description_source`, `job_type`, `job_url`, `location`, `work_mode`, `language`, `source_platform`, `scraped_at`, `content_hash`
- **Schema-stable JSON output** — all public tool-style APIs return JSON envelopes for consistent client parsing
- **Advanced filtering** — job type, remote-only, posting age, city-specific, easy apply, pagination offset
- **Progress reporting** — real-time progress updates via MCP context
- **Docker support** — single-image deployment
- **Fully self-contained** — scraper source vendored under `jobspy_mcp_server/jobspy_scrapers/`

## API Reference

The canonical API contract lives in [docs/API_Integration.md](docs/API_Integration.md).

Use that document for:

- MCP tool parameters and JSON response shapes
- CLI invocation and stdout contract
- MCP transport endpoint details
- migration guidance for older markdown-based helper outputs

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| MCP framework | [FastMCP](https://github.com/jlowin/fastmcp) + `mcp>=1.1.0` |
| Language | Python 3.10+ |
| Scraping | Custom HTTP scrapers (requests, tls-client, BeautifulSoup4) |
| Data processing | pandas, numpy |
| Text formatting | markdownify |
| Package manager | [uv](https://github.com/astral-sh/uv) |
| Build backend | Hatchling |
| Testing | pytest |
| Containerisation | Docker |

---

## Project Structure

```text
jobspy-mcp-server/
├── jobspy_mcp_server/
│   ├── __init__.py            # Package exports
│   ├── __main__.py            # python -m entrypoint
│   ├── cli.py                 # JSON-only standalone CLI entrypoint
│   ├── json_output.py         # Shared normalized job serialization
│   ├── server.py              # MCP tool definitions (scrape_jobs_tool, etc.)
│   └── jobspy_scrapers/       # Vendored scraper implementation
│       ├── __init__.py        # scrape_jobs() public API
│       ├── model.py           # JobPost, Country, and other data models
│       ├── util.py            # Shared utilities
│       ├── exception.py       # Custom exceptions
│       ├── linkedin/          # LinkedIn scraper
│       ├── indeed/            # Indeed scraper
│       ├── glassdoor/         # Glassdoor scraper
│       ├── google/            # Google Jobs scraper
│       ├── ziprecruiter/      # ZipRecruiter scraper
│       ├── bayt/              # Bayt (Middle East) scraper
│       ├── naukri/            # Naukri (India) scraper
│       ├── stepstone/         # Stepstone (Germany/DACH) scraper
│       ├── xing/              # Xing (Germany) scraper
│       ├── berlinstartupjobs/ # Berlin Startup Jobs scraper
│       ├── welcometothejungle/# Welcome to the Jungle scraper (Algolia API)
│       ├── eustartups/        # EU-Startups jobs board scraper
│       └── join/              # join.com scraper
├── test/
│   ├── test_jobspy_mcp.py     # Unit tests (mocked)
│   └── test_server.py         # MCP protocol smoke test
├── Dockerfile
├── pyproject.toml
├── requirements.lock          # Pinned dependency lockfile
├── THIRD_PARTY_LICENSES.md
└── LICENSE
```

---

## Installation

### Prerequisites

- Python 3.10 or higher
- [`uv`](https://github.com/astral-sh/uv) (recommended) **or** `pip`

### With uv (recommended)

```bash
git clone https://github.com/yourorg/jobspy-mcp-server
cd jobspy-mcp-server
uv sync
```

### With pip

```bash
git clone https://github.com/yourorg/jobspy-mcp-server
cd jobspy-mcp-server
pip install -e .
```

---

## Running the Server

**uv:**

```bash
uv run python -m jobspy_mcp_server
```

**Python:**

```bash
python -m jobspy_mcp_server
```

**Installed script entry point:**

```bash
jobspy-mcp-server
```

**Docker:**

```bash
docker build -t jobspy-mcp-server .
docker run --rm -it jobspy-mcp-server
```

The server communicates over **stdio** and is designed to be launched by an MCP client, not accessed via HTTP.

### MCP Inspector (interactive debugging UI)

To test the server locally without configuring a client, use the [MCP Inspector](https://github.com/modelcontextprotocol/inspector):

```bash
npx @modelcontextprotocol/inspector python -m jobspy_mcp_server
```

Then open `http://localhost:6274` in your browser.

#### Step-by-step: calling `scrape_jobs_tool` from the Inspector

1. **Start the Inspector** — run the command above. The terminal shows `MCP Inspector is up and running at http://localhost:6274`.
2. **Open the UI** — go to `http://localhost:6274` in your browser.
3. **Connect** — Click the **Connect** button in the top bar. The status indicator turns green when the server is connected.
4. **Browse tools** — Click the **Tools** tab in the left sidebar. You will see `scrape_jobs_tool`, `get_supported_countries`, `get_supported_sites`, and `get_job_search_tips`.
5. **Select `scrape_jobs_tool`** — click it. The right panel shows an input form with all parameters.
6. **Fill in parameters** — enter values in the form fields:
   - `search_term` (required): e.g. `software engineer`
   - `cities`: e.g. `["Munich", "Berlin", "Frankfurt"]` (optional; specify cities to limit search)
   - `country_indeed`: e.g. `germany` (default: usa)
   - `site_name`: e.g. `["indeed"]`
   - `results_wanted`: e.g. `5`
   - Leave other fields at their defaults or adjust as needed.
7. **Run the tool** — click the **Run Tool** button.
8. **View results** — the response appears in the panel below as a JSON envelope with `ok`, `jobs`, and `error`.

#### Example: JSON output in the Inspector

Set these parameters in the Inspector form:

| Field | Value |
| --- | --- |
| `search_term` | `android engineer` |
| `cities` | `["San Francisco"]` |
| `country_indeed` | `usa` |
| `site_name` | `["linkedin"]` |
| `results_wanted` | `3` |
| `linkedin_fetch_description` | `true` |

> **Important:** LinkedIn listings do not include job descriptions by default.
> Set `linkedin_fetch_description` to `true` to fetch the full description for each job.
> This makes one extra HTTP request per job, so it is slower.
> If you set it `false`, the `description` field will be `null` for
> LinkedIn results. This does not affect other sites like Indeed or Glassdoor,
> which include descriptions automatically.

The response will be a JSON envelope like:

```json
{
  "ok": true,
  "jobs": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "company_name": "Acme Corp",
      "role_title": "Android Engineer",
      "description": "...",
      "description_source": "detail_page",
      "job_type": "fulltime",
      "job_url": "https://www.linkedin.com/jobs/view/1234567890",
      "location": "San Francisco, CA",
      "work_mode": "hybrid",
      "language": "English",
      "source_platform": "linkedin",
      "scraped_at": "2026-04-03T09:00:00.000000+00:00",
      "content_hash": "3af6df4f2570a7e2d23c76fc6e43d65ff15ec1881a627f2f6fb652f9d4a686f5"
    }
  ],
  "error": null
}
```

#### Troubleshooting the Inspector

- **"Connect" button stays grey** — make sure the server process started without errors in your terminal. Check that `python -m jobspy_mcp_server` runs cleanly on its own.
- **Tool returns empty results** — try `indeed` as the site (most reliable), use a broad `search_term`, and reduce `results_wanted` to `3`.
- **`site_name` format** — in the Inspector form, enter it as a JSON array: `["indeed"]` or `["indeed", "linkedin"]`. Do not use plain comma-separated strings.
- **Port conflict** — if port 6274 is in use, the Inspector will print the alternate URL in the terminal.

---

## MCP Client Configuration

### Claude Desktop

Windows config path: `%APPDATA%\Claude\claude_desktop_config.json`  
macOS config path: `~/Library/Application Support/Claude/claude_desktop_config.json`

**Using uv (recommended):**

```json
{
  "mcpServers": {
    "jobspy": {
      "command": "uv",
      "args": ["run", "python", "-m", "jobspy_mcp_server"],
      "cwd": "/absolute/path/to/jobspy-mcp-server"
    }
  }
}
```

**Using installed script:**

```json
{
  "mcpServers": {
    "jobspy": {
      "command": "jobspy-mcp-server"
    }
  }
}
```

**Using Docker:**

```json
{
  "mcpServers": {
    "jobspy": {
      "command": "docker",
      "args": ["run", "--rm", "-i", "jobspy-mcp-server"]
    }
  }
}
```

After editing the config, restart Claude Desktop.

### OpenClaw

OpenClaw does not have native MCP client support, so the integration uses two bridges:

| Method | OpenClaw Tool | Transport | Best For |
| --- | --- | --- | --- |
| **CLI wrapper** | `exec` | stdin/stdout | Quick setup, no server process |
| **HTTP endpoint** | `web_fetch` | SSE / Streamable-HTTP | Persistent service, multiple clients |

**Quick start — CLI (exec):**

```bash
# Install the package (once)
pip install -e /path/to/jobspy-mcp-server

# Test the CLI (JSON output)
jobspy-search "python developer" --cities "Munich,Berlin,Frankfurt" --country "Germany" --sites "linkedin" --results 5

# Pipeline smoke test (OpenClaw/developer integration)
jobspy-search "software engineer" --cities "Berlin" --sites "stepstone,xing" --job-type "contract" --results 1
```

**Quick start — HTTP (web_fetch):**

```bash
# Start the server with SSE transport
jobspy-mcp-server --transport sse --host 127.0.0.1 --port 8765

# SSE endpoint: GET  http://127.0.0.1:8765/sse
# Messages:     POST http://127.0.0.1:8765/messages
```

An OpenClaw Skill is included at [`assets/openclaw-skill/SKILL.md`](assets/openclaw-skill/SKILL.md).  
Copy it to your OpenClaw workspace:

```bash
# Windows
copy assets\openclaw-skill\SKILL.md %USERPROFILE%\.openclaw\workspace\skills\jobspy-search\SKILL.md

# macOS / Linux
cp assets/openclaw-skill/SKILL.md ~/.openclaw/workspace/skills/jobspy-search/SKILL.md
```

For the full integration guide — endpoints, JSON-RPC examples, troubleshooting — see [`docs/openclaw-integration.md`](docs/openclaw-integration.md).

---

## How to Search for Jobs

Once the server is connected to a client, you can search for jobs through natural language prompts or by invoking the tool directly.

### Natural Language (Claude Desktop)

Type in the chat:

```text
Search for Python developer jobs in New York on LinkedIn
```

```text
Find remote data scientist roles on Indeed posted in the last 48 hours
```

```text
Look for full-time software engineer jobs in London using LinkedIn and Glassdoor, fetch full descriptions
```

```text
Find senior Java developer contract jobs on LinkedIn and Indeed, return 15 results
```

The client automatically translates these into `scrape_jobs_tool` calls.

### Direct Tool Calls

**LinkedIn only:**

```json
{
  "search_term": "software engineer",
  "location": "San Francisco, CA",
  "site_name": ["linkedin"],
  "results_wanted": 10,
  "linkedin_fetch_description": true
}
```

**LinkedIn + Indeed combined:**

```json
{
  "search_term": "data scientist",
  "location": "New York, NY",
  "site_name": ["linkedin", "indeed"],
  "results_wanted": 15,
  "hours_old": 72
}
```

**Remote jobs across all major boards:**

```json
{
  "search_term": "frontend developer",
  "is_remote": true,
  "site_name": ["linkedin", "indeed", "glassdoor"],
  "job_type": "fulltime",
  "results_wanted": 15
}
```

**India / Naukri regional search:**

```json
{
  "search_term": "machine learning engineer",
  "location": "Bangalore",
  "site_name": ["naukri", "linkedin"],
  "results_wanted": 15
}
```

**Middle East / Bayt search:**

```json
{
  "search_term": "project manager",
  "location": "Dubai",
  "site_name": ["bayt", "indeed"],
  "country_indeed": "united arab emirates",
  "results_wanted": 15
}
```

**Structured JSON output (default):**

```json
{
  "search_term": "android engineer",
  "location": "San Francisco, CA",
  "site_name": ["linkedin"],
  "results_wanted": 5
}
```

Returns a JSON envelope with stable top-level keys: `ok`, `jobs`, and `error`.

- Success: `ok=true`, `jobs=[...]`, `error=null`
- Empty results: `ok=true`, `jobs=[]`, `error=null`
- Validation/runtime failure: `ok=false`, `jobs=[]`, `error={"code":"...","message":"..."}`

Each job object contains only: `id` (UUID), `company_name`, `role_title`, `description`,
`description_source`, `job_type`, `job_url`, `location`, `work_mode`, `language`,
`source_platform`, `scraped_at`, and `content_hash` where
`content_hash = SHA256(title + company + location)` after normalization.

---

## MCP Tools Reference

### `scrape_jobs_tool`

Search for jobs across multiple job boards.

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `search_term` | string | **required** | Main search keyword(s), for example `"python developer"`. |
| `cities` | list[string] | `[]` | List of cities to search (e.g., `["Munich", "Berlin", "Frankfurt"]`). If specified, search is limited to these cities only. Leave empty for no city filter. |
| `site_name` | list[string] | `["linkedin"]` | Supported values: `linkedin`, `indeed`, `glassdoor`, `zip_recruiter`, `google`, `bayt`, `naukri`, `stepstone`, `xing`, `berlin_startup_jobs`, `welcome_to_the_jungle`, `eu_startups`, `join`. Minimum 1 and maximum 5 sites per request. |
| `results_wanted` | int | `1` | Per-site desired result count. Guardrailed to 1-15 and treated as a per-site extraction cap when city fan-out is used. |
| `job_type` | string | `null` | Supported values come from the internal `JobType` enum: `fulltime`, `parttime`, `internship`, `contract`, `temporary`, `other` and more aliases. |
| `work_mode` | string | `null` | Supported values: `remote`, `hybrid`, `on-site`. |
| `is_remote` | bool | preference-derived | Enables remote-only filtering where supported. If omitted, runtime preference defaults are applied. |
| `hours_old` | int | `24` | Filters by posting age where supported. Guardrailed to 1-72. |
| `easy_apply` | bool | `false` | Easy-apply filter where supported. |
| `country_indeed` | string | `"usa"` | Country enum selector. Primarily used by Indeed and Glassdoor. |
| `linkedin_fetch_description` | bool | `true` | Enables per-job detail fetch on LinkedIn and Naukri (slower). |
| `offset` | int | `0` | Pagination offset. Behavior varies by provider and is also applied in the final combined DataFrame. |
| `verbose` | int | `1` | Logging level: `0` errors, `1` warnings, `2` info. |

Parameter notes:

- `site_name` is validated against a fixed allow-list in the server. Any invalid value returns an error.
- `site_name` supports up to 5 values per request.
- `results_wanted` is a per-site request cap across city fan-out. Example: `results_wanted=1` targets up to one extracted job per selected site.
- `country_indeed` accepts aliases like `usa`, `us`, `united states`. Use `get_supported_countries` for the complete list.
- `linkedin_fetch_description=true` increases runtime because it triggers additional page/API fetches.

### `get_supported_countries`

Returns the full list of country identifiers accepted by `country_indeed`.

```text
What countries are supported for job searches?
```

### `get_supported_sites`

Returns all supported job board names with descriptions and usage guidance.

```text
What job boards can I search?
```

### `get_job_search_tips`

Returns an in-depth guide covering search term optimisation, site selection, performance tips, and common troubleshooting.

```text
Give me tips for finding jobs faster
```

---

## Supported Job Boards

| `site_name` value | Platform | Region coverage | Internal behavior notes |
| --- | --- | --- | --- |
| `linkedin` | LinkedIn | Global | Uses offset pagination with a practical hard stop near 1000 records. Public API supports `cities`, remote filters, job type, recency, easy apply, and optional full-description fetch. |
| `indeed` | Indeed | Multi-country | Uses country-specific domain/API codes from `country_indeed`. Public API supports `cities`, recency, job type, remote, and easy apply with provider-specific query branching. |
| `glassdoor` | Glassdoor | Multi-country | Uses Glassdoor domain mapped from `country_indeed`. Public API supports `cities`, remote filters, recency, job type, and easy apply. Results are capped internally at 900. |
| `zip_recruiter` | ZipRecruiter | US/Canada focus | Cookie + token pagination flow. Does not use `country_indeed`. Limited advanced filtering compared to LinkedIn or Indeed. |
| `google` | Google Jobs | Global aggregation | Query-built scraping with optional internal overrides and support for public API filters such as remote, job type, recency, and `cities`. Results capped internally at 900. |
| `bayt` | Bayt | Middle East focus | HTML parsing flow. Uses search term and paging primarily; advanced filters are limited. |
| `naukri` | Naukri | India focus | JSON API flow with extra fields (`skills`, `experience_range`, `company_rating`, etc.). Public API supports `cities`, remote filters, recency, and optional detailed description fetch. |
| `stepstone` | Stepstone | Germany/DACH focus | HTML parsing flow. Supports search term, city-oriented filtering, and paging. Strong coverage for German and European job markets. |
| `xing` | Xing | Germany focus | HTML parsing flow. Supports search term, city-oriented filtering, and paging. German professional networking platform with job listings. |

### Provider Parameter Support Matrix

Legend: `Yes` = directly supported, `Partial` = supported with caveat/provider-specific behavior, `No` = ignored or not implemented.

| Provider | `cities` | `country_indeed` | `is_remote` | `job_type` | `hours_old` | `easy_apply` | `offset` | `linkedin_fetch_description` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LinkedIn | Yes | No (fixed worldwide) | Yes | Yes | Yes | Yes | Yes | Yes |
| Indeed | Yes | Yes | Yes | Yes | Partial (query branch rules) | Partial (query branch rules) | Yes | No |
| Glassdoor | Yes | Yes | Yes | Yes | Yes | Yes | Yes | No |
| ZipRecruiter | Yes | No (US/CA flow) | No | No | No | No | Partial | No |
| Google Jobs | Yes | No | Yes | Yes | Yes | No | Yes | No |
| Bayt | Partial | No (fixed worldwide) | No | No | No | No | Partial | No |
| Naukri | Yes | No (India focus) | Yes | No | Yes | No | Yes | Yes |
| Stepstone | Yes | No (Germany focus) | No | No | No | No | Partial | No |
| Xing | Yes | No (Germany focus) | No | No | No | No | Partial | No |

### Provider Caveats and Limits

- LinkedIn: stricter anti-bot behavior and backoff sensitivity than other sources.
- Indeed: country selection is meaningful and should be set for non-US searches.
- Glassdoor: internally caps requested results to 900.
- Google Jobs: internally caps requested results to 900 and depends on cursor availability.
- ZipRecruiter: strongest fit for US/Canada; global behavior is limited.
- Bayt, Naukri: regional providers with fewer advanced filter guarantees.
- Stepstone, Xing: German/DACH regional providers with HTML-based scraping.

---

## How to Add a New Provider

This project uses a provider-per-module architecture under `jobspy_mcp_server/jobspy_scrapers/`.

### 1. Create provider module

Create a new folder:

`jobspy_mcp_server/jobspy_scrapers/<new_provider>/`

Recommended files:

- `__init__.py` (required): scraper class implementation.
- `constant.py` (optional but recommended): URLs, payload templates, selectors, headers.
- `util.py` (optional): provider-specific parsing helpers.

Implement a class inheriting the abstract `Scraper` and return `JobResponse` from `scrape(scraper_input: ScraperInput)`.

### 2. Register provider enum

Update `Site` in `jobspy_mcp_server/jobspy_scrapers/model.py` with the new string value used by `site_name`.

Example:

```python
class Site(Enum):
  # ... existing providers
  MY_PROVIDER = "my_provider"
```

### 3. Add scraper mapping

Update `jobspy_mcp_server/jobspy_scrapers/__init__.py`:

- Add import for your new scraper class.
- Add mapping in `SCRAPER_MAPPING`.

Example:

```python
from jobspy_mcp_server.jobspy_scrapers.my_provider import MyProvider

SCRAPER_MAPPING = {
  # ... existing mappings
  Site.MY_PROVIDER: MyProvider,
}
```

### 4. Expose provider in MCP layer

Update the validation allow-list in `jobspy_mcp_server/guardrails.py`:

- Add your provider to `VALID_SITES`.
- Add description in `get_supported_sites` output.
- Optionally add a direct usage example in README (recommended).

### 5. Follow data contract expectations

Populate `JobPost` consistently:

- Required quality fields: `title`, `job_url`, `company_name`, `location` where available.
- Optional enrichment: `description`, compensation fields, `date_posted`, `job_type`, `is_remote`.
- Normalize text output with existing converters where needed (markdown/plain).

### 6. Handle errors and resilience

- Catch provider-specific request/parse failures and return `JobResponse(jobs=[])` instead of crashing the whole run.
- Use provider logger via existing `create_logger` utility.
- Add controlled delays/backoff for anti-bot or rate-limited providers.

### 7. Security checklist (required)

- Validate and normalize any scraped URLs before returning them.
- Avoid returning unsafe raw HTML unless intentionally required.
- Prefer markdown/plain conversion for descriptions.
- Do not hardcode secrets, API keys, or credentials in provider modules.

### 8. Testing checklist

Add or extend tests in `test/`:

- `test_jobspy_mcp.py`: validate the new site name passes `scrape_jobs_tool` validation and appears in supported sites output.
- Provider unit tests: parser robustness, empty-result handling, pagination behavior, and offset/result slicing.
- `test_server.py`: ensure MCP server structure/tools remain intact.

### 9. Common integration mistakes

- Added enum but forgot `SCRAPER_MAPPING` import/entry.
- Added scraper mapping but forgot `guardrails.py` `VALID_SITES` allow-list.
- Returned raw structures instead of `JobResponse`/`JobPost` schema.
- Ignored offset/results slicing and produced unbounded result sets.
- Added provider but forgot README supported-site documentation.

---

## Configuration

No environment variables are required for basic operation. Optional runtime behaviour:

| Setting | How to configure |
| --- | --- |
| Logging verbosity | Set `verbose` parameter in each tool call (`0`/`1`/`2`) |
| Proxy support | Pass `proxies` directly into the underlying scraper if extending the server |
| TLS certificate | Pass `ca_cert` path via the scraper layer for corporate proxies |
| Description format | Hard-coded to `"markdown"` in `server.py`; change `description_format` to `"html"` or `"plain"` if needed |
| ToS-restricted scrapers | Set env-var `JOBSPY_RESPECT_ROBOTS=true` to disable `welcome_to_the_jungle` and `join` scrapers (they will return zero jobs and log a warning instead of scraping) |

---

## Testing

```bash
# Run all unit tests (no network required)
uv run pytest test -v

# Exclude integration tests (default CI mode)
uv run pytest test -q -m "not integration"

# Run integration tests (live network, real job boards)
uv run pytest test -v -m integration

# Run a specific file
uv run pytest test/test_jobspy_mcp.py -v
uv run pytest test/test_server.py -v
```

With `pip` instead of `uv`:

```bash
pytest test -v
```

---

## Build & Deployment

### Local editable install

```bash
uv sync
# or
pip install -e .
```

### Docker

```bash
# Build
docker build -t jobspy-mcp-server .

# Run (stdio mode — attach via MCP client)
docker run --rm -it jobspy-mcp-server
```

### Package build (wheel/sdist)

```bash
uv build
# outputs dist/jobspy_mcp_server-1.0.0-*.whl
```

---

## Troubleshooting

### Module or import errors

```bash
uv sync            # reinstall all deps
python -m jobspy_mcp_server   # confirm the entry point starts cleanly
```

### No results returned

- Broaden `search_term` (fewer words)
- Try `indeed` as a single site first
- Check city spelling in `cities`; for non-US searches set `country_indeed` explicitly

### Rate limiting / HTTP 429

- Reduce `results_wanted` (start with 10)
- Avoid searching LinkedIn for high volumes
- Add spacing between consecutive searches
- Use `proxies` for repeated automated searches

### Claude Desktop does not detect tools

- Validate the `claude_desktop_config.json` is valid JSON
- Confirm `cwd` points to the repository root
- Restart Claude Desktop after config changes
- Run the server manually once to confirm no startup errors

### `linkedin_fetch_description` is very slow

- Only enable this when you need full descriptions; it makes an additional HTTP request per job

---

## Contributing

1. Fork the repository and create a feature branch.
2. Make changes with tests where applicable.
3. Ensure all unit tests pass: `uv run pytest test -q -m "not integration"`
4. Open a pull request with a clear description of the change.

Code style is enforced by `black` (line length 88). Run before committing:

```bash
uv run black .
```

---

## Attribution

The scraper implementation (`jobspy_mcp_server/jobspy_scrapers/`) is derived from
[JobSpy](https://github.com/cullenwatson/JobSpy) by Cullen Watson (MIT License) and vendored
into this repository for single-project deployment.

Full license text is in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

---

## License

MIT License — see [LICENSE](LICENSE) for details.
