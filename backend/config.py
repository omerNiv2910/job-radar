"""Settings for Positions Radar. Every value can be overridden with an environment variable."""

import os
from pathlib import Path

# Starting list of search terms. You can add or remove terms on the board (saved in
# data/settings.json). A job is shown only if its title contains one of the terms
# (case-insensitive, "FP & A" and "FP&A" are treated the same).
DEFAULT_TERMS = [
    "FP&A analyst",
    "Senior FP&A analyst",
    "Financial planning analyst",
    "Finance business partner",
]

# Where to search. LinkedIn takes any free-text location.
LOCATION = os.getenv("RADAR_LOCATION", "Israel")

# Glassdoor needs a country site to search through. Glassdoor has no Israeli site,
# so the default is glassdoor.com, which still searches by the location above.
GLASSDOOR_COUNTRY = os.getenv("RADAR_GLASSDOOR_COUNTRY", "usa")

# Only jobs posted in the last N days (3 weeks).
MAX_AGE_DAYS = int(os.getenv("RADAR_MAX_AGE_DAYS", "21"))

# Results to request per site, per search term.
RESULTS_PER_SEARCH = int(os.getenv("RADAR_RESULTS_PER_SEARCH", "50"))

# Seconds to wait between searches, to avoid being rate-limited.
PAUSE_BETWEEN_SEARCHES = float(os.getenv("RADAR_PAUSE_SECONDS", "4"))

SITES = [s.strip() for s in os.getenv("RADAR_SITES", "linkedin,glassdoor").split(",") if s.strip()]

# Password for the board. When set (e.g. on the hosted version), the browser asks
# for it once; any user name works. Leave empty to run without a password locally.
PASSWORD = os.getenv("RADAR_PASSWORD", "")

# Scrape automatically when the board is older than this many hours (0 = off).
AUTO_SCRAPE_HOURS = float(os.getenv("RADAR_AUTO_SCRAPE_HOURS", "0"))

# Show the "Load demo data" button. Turned off on the hosted version so made-up
# jobs never mix with real ones.
ALLOW_DEMO = os.getenv("RADAR_ALLOW_DEMO", "true").lower() in ("1", "true", "yes")

# Postgres connection string (e.g. from a free Neon database). When set, data is
# kept in the database instead of JSON files, so it survives restarts on free hosting.
DATABASE_URL = os.getenv("DATABASE_URL", "")

DATA_DIR = Path(os.getenv("RADAR_DATA_DIR", Path(__file__).resolve().parent / "data"))
JOBS_FILE = DATA_DIR / "jobs.json"
APPLIED_FILE = DATA_DIR / "applied.json"
SETTINGS_FILE = DATA_DIR / "settings.json"

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
