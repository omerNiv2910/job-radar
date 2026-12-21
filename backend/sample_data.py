"""Made-up jobs for `python scraper.py --demo`, so the board can be tried without scraping.

The companies and links are placeholders, not real postings.
"""

from datetime import date, datetime, timedelta, timezone

from scraper import make_job

_SAMPLES = [
    ("linkedin", "FP&A Analyst", "Acme Analytics", "Tel Aviv-Yafo, Israel", 0),
    ("linkedin", "Senior FP&A Analyst", "Northwind Cloud", "Herzliya, Israel", 1),
    ("glassdoor", "Financial Planning Analyst", "Contoso Payments", "Ramat Gan, Israel", 2),
    ("linkedin", "Finance Business Partner - R&D", "Globex Semiconductors", "Haifa, Israel", 3),
    ("glassdoor", "Senior FP & A Analyst", "Initech", "Petah Tikva, Israel", 4),
    ("linkedin", "Financial Planning Analyst (Hybrid)", "Umbrella Health", "Jerusalem, Israel", 5),
    ("glassdoor", "Finance Business Partner", "Stark Mobility", "Tel Aviv-Yafo, Israel", 6),
    ("linkedin", "Senior Finance Business Partner", "Wayne Fintech", "Tel Aviv-Yafo, Israel", 2),
    ("glassdoor", "FP&A Analyst, EMEA", "Hooli", "Tel Aviv-Yafo, Israel", 1),
    # These don't match any default term, so the filter leaves them out:
    ("linkedin", "Accountant", "Acme Analytics", "Tel Aviv-Yafo, Israel", 1),
    ("glassdoor", "FP&A Manager", "Globex Semiconductors", "Haifa, Israel", 2),
]


def sample_jobs(today: date) -> list[dict]:
    now = datetime.now(timezone.utc)
    jobs = []
    for i, (source, title, company, location, days_ago) in enumerate(_SAMPLES):
        url = (f"https://www.linkedin.com/jobs/view/{4400000000 + i}" if source == "linkedin"
               else f"https://www.glassdoor.com/job-listing/demo?jl={1009000000 + i}")
        exact = None
        if source == "linkedin" and days_ago == 0:
            exact = now - timedelta(minutes=7)  # LinkedIn shows "7 minutes ago"
        elif source == "linkedin" and days_ago == 1:
            exact = now - timedelta(hours=5)
        posted = (exact.date() if exact else today - timedelta(days=days_ago)).isoformat()
        jobs.append(make_job(source, title, company, location, url, posted, None,
                             posted_at=exact.isoformat(timespec="seconds") if exact else None))
    return jobs
