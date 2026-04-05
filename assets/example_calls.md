# Example MCP Calls for Job Search

This file contains example MCP tool calls and their expected outputs.

## Basic Search with Cities

### Request
```json
{
  "tool": "scrape_jobs_tool",
  "params": {
    "search_term": "software engineer",
    "cities": ["Munich", "Berlin", "Frankfurt"],
    "country_indeed": "germany",
    "results_wanted": 10,
    "site_name": ["indeed", "linkedin"]
  }
}
```

### Response
```json
[
  {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "external_id": "indeed_abc123",
    "company_name": "TechCorp Inc.",
    "role_title": "Software Engineer",
    "description": "We are looking for a talented Software Engineer to join our team...",
    "job_url": "https://indeed.com/viewjob?jk=abc123",
    "location": "Munich, Germany",
    "language": "English",
    "source_platform": "indeed",
    "scraped_at": "2026-04-05T12:00:00+00:00",
    "content_hash": "0cb62f2d07c0ecb8c80b25949b73e5a7bde9f43af8c9459ff18ea48b868cd1f0"
  },
  {
    "id": "550e8400-e29b-41d4-a716-446655440001",
    "external_id": "linkedin_123456789",
    "company_name": "StartupXYZ",
    "role_title": "Senior Software Engineer",
    "description": "Join our growing team as a Senior Software Engineer...",
    "job_url": "https://linkedin.com/jobs/view/123456789",
    "location": "Berlin, Germany",
    "language": "English",
    "source_platform": "linkedin",
    "scraped_at": "2026-04-05T12:00:00+00:00",
    "content_hash": "06eebea261d4e78be0db4eb32973fd11be8b1632634e7bbf1ad1a6ef6cc8396b"
  }
]
```

---

## Remote Jobs Search (No City Filter)

### Request
```json
{
  "tool": "scrape_jobs_tool",
  "params": {
    "search_term": "Python developer",
    "is_remote": true,
    "site_name": ["indeed", "zip_recruiter"],
    "results_wanted": 20
  }
}
```

---

## Recent Data Science Jobs in Multiple US Cities

### Request
```json
{
  "tool": "scrape_jobs_tool",
  "params": {
    "search_term": "data scientist",
    "cities": ["Boston", "New York", "San Francisco"],
    "country_indeed": "usa",
    "hours_old": 48,
    "site_name": ["linkedin", "glassdoor", "indeed"],
    "linkedin_fetch_description": true
  }
}
```

---

## Entry-Level with Easy Apply

### Request
```json
{
  "tool": "scrape_jobs_tool",
  "params": {
    "search_term": "junior developer",
    "cities": ["New York"],
    "country_indeed": "usa",
    "job_type": "fulltime",
    "easy_apply": true,
    "site_name": ["indeed", "zip_recruiter"],
    "results_wanted": 30
  }
}
```

---

## International Search (Germany)

### Request
```json
{
  "tool": "scrape_jobs_tool",
  "params": {
    "search_term": "software developer",
    "location": "Berlin",
    "country_indeed": "germany",
    "site_name": ["indeed"],
    "results_wanted": 15
  }
}
```

---

## Helper Tools

### Get Supported Sites
```json
{
  "tool": "get_supported_sites",
  "params": {}
}
```

### Get Supported Countries
```json
{
  "tool": "get_supported_countries",
  "params": {}
}
```

### Get Job Search Tips
```json
{
  "tool": "get_job_search_tips",
  "params": {}
}
```
