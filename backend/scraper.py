"""Fetch FP&A-style jobs from LinkedIn and Glassdoor and save them for the board.

Run it on its own:
    python scraper.py            # scrape LinkedIn + Glassdoor (last 3 weeks)
    python scraper.py --demo     # write sample jobs instead (no network needed)
    python scraper.py --add-term "Budget analyst"      # save a new search term, then scrape
    python scraper.py --term "Controller"              # one-off search, terms not saved
    python scraper.py --list-terms

The server (server.py) calls `refresh()` from here when you press "Refresh" on the board.
"""

import argparse
import hashlib
import math
import re
import time
from datetime import date, datetime, timedelta, timezone

import config
import storage


# --------------------------------------------------------------------------- #
# Title matching
# --------------------------------------------------------------------------- #

def normalize(text: str) -> str:
    """Lower-case, unify '&' spacing ("FP & A" -> "fp&a") and collapse whitespace."""
    text = (text or "").lower()
    text = re.sub(r"\s*&\s*", "&", text)
    text = re.sub(r"[^\w&]+", " ", text)
    return " ".join(text.split())


def match_title(title: str, terms: list[str]) -> str | None:
    """Return the most specific search term contained in `title`, or None."""
    norm = f" {normalize(title)} "
    hits = [t for t in terms if normalize(t) and f" {normalize(t)} " in norm]
    return max(hits, key=len) if hits else None


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _clean(value):
    """pandas gives NaN for missing values; turn those into None."""
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _location_text(loc) -> str:
    loc = _clean(loc)
    if not loc:
        return ""
    if isinstance(loc, dict):
        parts = [loc.get("city"), loc.get("state")]
        country = loc.get("country")
        if isinstance(country, (list, tuple)):
            country = country[0] if country else None
        if country is not None and not isinstance(country, str):
            country = getattr(country, "name", str(country)).title()
        parts.append(country)
        return ", ".join(str(p) for p in parts if p)
    return str(loc)


def _iso_date(value) -> str | None:
    value = _clean(value)
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10]
    try:
        return datetime.fromisoformat(str(value)).date().isoformat()
    except ValueError:
        return None


def job_id(source: str, url: str) -> str:
    return hashlib.sha1(f"{source}|{url}".encode()).hexdigest()[:16]


def make_job(source, title, company, location, url, posted, matched,
             posted_at: str | None = None) -> dict:
    """`posted` is the posting date (YYYY-MM-DD). `posted_at` is a more exact UTC time
    when the site gives one (LinkedIn's "2 hours ago"), so the board can show hours."""
    return {
        "id": job_id(source, url),
        "source": source,
        "title": title,
        "company": company or "",
        "location": location or "",
        "url": url,
        "date_posted": posted,
        "posted_at": posted_at,
        "matched": matched,
    }


# --------------------------------------------------------------------------- #
# Exact posting times
# --------------------------------------------------------------------------- #

_AGO = re.compile(r"(\d+)\s*(second|minute|min|hour|hr|day|week|month)s?\s+ago", re.I)
_UNIT_SECONDS = {"second": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600,
                 "day": 86400, "week": 7 * 86400, "month": 30 * 86400}


def parse_ago(text: str, now: datetime) -> datetime | None:
    """Turn a site's "2 hours ago" / "just now" into a UTC time. Only minute and hour
    texts are precise enough to keep; days and weeks are already covered by the date."""
    text = (text or "").strip().lower()
    if text in ("just now", "moments ago", "now"):
        return now
    m = _AGO.search(text)
    if not m:
        return None
    unit = m.group(2).lower()
    if unit not in ("second", "minute", "min", "hour", "hr"):
        return None
    return now - timedelta(seconds=int(m.group(1)) * _UNIT_SECONDS[unit])


# LinkedIn's job cards show "2 hours ago", but JobSpy keeps only the date. This wraps
# JobSpy's card parser to also note that text, keyed by the job's URL.
_LINKEDIN_AGO: dict[str, str] = {}


def _capture_linkedin_ago() -> None:
    try:
        from jobspy.linkedin import LinkedIn
    except ImportError:
        return
    if getattr(LinkedIn, "_radar_ago", False):
        return
    original = LinkedIn._process_job

    def process(self, job_card, job_id):
        post = original(self, job_card, job_id)
        try:
            tag = job_card.find("time")
            if tag is not None:
                _LINKEDIN_AGO[post.job_url] = tag.get_text(" ", strip=True)
        except Exception:
            pass  # the exact time is a nice-to-have; never lose the job over it
        return post

    LinkedIn._process_job = process
    LinkedIn._radar_ago = True


def _sort_key(job: dict) -> str:
    return job.get("posted_at") or job.get("date_posted") or ""


def _is_recent(posted: str | None, today: date) -> bool:
    if not posted:
        return True  # the site already filtered by age; keep jobs with no date
    return (today - date.fromisoformat(posted)).days <= config.MAX_AGE_DAYS


# --------------------------------------------------------------------------- #
# Scraping
# --------------------------------------------------------------------------- #

def scrape_site(site: str, terms: list[str]) -> tuple[list[dict], str | None]:
    """Scrape one site for every search term. Returns (jobs, error message or None)."""
    from jobspy import scrape_jobs  # imported here so --demo and tests need no network libs

    _capture_linkedin_ago()
    jobs, errors = [], []
    for i, term in enumerate(terms):
        if i:
            time.sleep(config.PAUSE_BETWEEN_SEARCHES)  # LinkedIn rate-limits rapid searches
        try:
            df = scrape_jobs(
                site_name=[site],
                search_term=term,
                location=config.LOCATION,
                results_wanted=config.RESULTS_PER_SEARCH,
                hours_old=config.MAX_AGE_DAYS * 24,
                country_indeed=config.GLASSDOOR_COUNTRY if site == "glassdoor" else "usa",
                verbose=0,
            )
        except Exception as exc:  # one failed search shouldn't kill the rest
            errors.append(f"{term}: {exc}")
            continue
        for err in (df.attrs.get("errors") or {}).values():
            errors.append(f"{term}: {err}")
        for row in df.to_dict("records"):
            title = _clean(row.get("title")) or ""
            matched = match_title(title, terms)
            url = _clean(row.get("job_url"))
            if not matched or not url:
                continue
            posted = _iso_date(row.get("date_posted"))
            exact = parse_ago(_LINKEDIN_AGO.pop(url, ""), datetime.now(timezone.utc))
            if exact and not posted:
                posted = exact.date().isoformat()
            jobs.append(make_job(
                source=site,
                title=title,
                company=_clean(row.get("company")),
                location=_location_text(row.get("location")),
                url=url,
                posted=posted,
                matched=matched,
                posted_at=exact.isoformat(timespec="seconds") if exact else None,
            ))
    error = None
    if errors and not jobs:
        error = "; ".join(dict.fromkeys(errors))[:500]
    return jobs, error


def merge(old_jobs: list[dict], new_jobs: list[dict], today: date, terms: list[str]) -> list[dict]:
    """Combine the previous board with fresh results, drop duplicates and stale jobs.

    Jobs kept from earlier runs are matched again against the current terms, so
    removing a term also removes its jobs from the board.
    """
    by_id: dict[str, dict] = {}
    for job in old_jobs:
        matched = match_title(job["title"], terms)
        if matched:
            by_id[job["id"]] = {**job, "matched": matched}
    for job in new_jobs:
        existing = by_id.get(job["id"])
        job = {**job, "first_seen": (existing or job).get("first_seen") or today.isoformat()}
        if existing and not job.get("posted_at") and existing.get("posted_at"):
            # LinkedIn says "1 day ago" once a post is older: keep the exact time seen earlier.
            job["posted_at"] = existing["posted_at"]
            job["date_posted"] = existing.get("date_posted") or job.get("date_posted")
        by_id[job["id"]] = job

    # The same posting can come back for several search terms or with tracking
    # parameters in the URL; also collapse same title + company on the same site.
    seen, result = set(), []
    for job in sorted(by_id.values(), key=_sort_key, reverse=True):
        key = (job["source"], normalize(job["title"]), normalize(job["company"]))
        if key in seen or not _is_recent(job.get("date_posted"), today):
            continue
        seen.add(key)
        result.append(job)
    return result


def refresh(demo: bool = False, terms: list[str] | None = None) -> dict:
    """Scrape all sites, merge into the stored board and save. Returns the new payload.

    `terms` overrides what to search for on this run only. Jobs already on the
    board stay if they match a saved term or one of these.
    """
    saved = storage.load_terms()
    terms = terms or saved
    keep_terms = list(dict.fromkeys(saved + terms))
    today = datetime.now(timezone.utc).date()
    previous = storage.load_jobs()
    sources = dict(previous.get("sources") or {})
    fresh: list[dict] = []

    if demo:
        from sample_data import sample_jobs
        fresh = [j for j in sample_jobs(today) if match_title(j["title"], terms)]
        for site in config.SITES:
            sources[site] = {"ok": True, "count": sum(j["source"] == site for j in fresh),
                             "error": None, "demo": True}
    else:
        for site in config.SITES:
            jobs, error = scrape_site(site, terms)
            fresh.extend(jobs)
            sources[site] = {"ok": error is None, "count": len(jobs), "error": error}

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "location": config.LOCATION,
        "terms": keep_terms,
        "sources": sources,
        "jobs": merge(previous.get("jobs") or [], fresh, today, keep_terms),
    }
    storage.save_jobs(payload)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="write sample jobs instead of scraping")
    parser.add_argument("--term", action="append", metavar="TEXT",
                        help="search for this term on this run only (repeatable); "
                             "default: the saved terms")
    parser.add_argument("--add-term", action="append", metavar="TEXT", help="add a term to the saved list")
    parser.add_argument("--remove-term", action="append", metavar="TEXT", help="remove a term from the saved list")
    parser.add_argument("--list-terms", action="store_true", help="print the saved terms and exit")
    args = parser.parse_args()

    if args.add_term or args.remove_term:
        terms = storage.load_terms()
        drop = {normalize(t) for t in args.remove_term or []}
        terms = [t for t in terms if normalize(t) not in drop]
        for t in args.add_term or []:
            if normalize(t) and normalize(t) not in {normalize(x) for x in terms}:
                terms.append(t.strip())
        storage.save_terms(terms)
    if args.list_terms or args.add_term or args.remove_term:
        print("Saved search terms:")
        for t in storage.load_terms():
            print(f"  - {t}")
        if args.list_terms:
            return

    payload = refresh(demo=args.demo, terms=args.term)
    for site, info in payload["sources"].items():
        status = "ok" if info["ok"] else f"FAILED - {info['error']}"
        print(f"{site:10} {info['count']:3} matching jobs  ({status})")
    print(f"{len(payload['jobs'])} jobs on the board -> {config.JOBS_FILE}")


if __name__ == "__main__":
    main()
