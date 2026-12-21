import os
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

TERMS = list(config.DEFAULT_TERMS)


TEST_DB = os.getenv("TEST_DATABASE_URL", "")


@pytest.fixture(params=["files", "database"])
def client(request, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "JOBS_FILE", tmp_path / "jobs.json")
    monkeypatch.setattr(config, "APPLIED_FILE", tmp_path / "applied.json")
    monkeypatch.setattr(config, "SETTINGS_FILE", tmp_path / "settings.json")
    if request.param == "database":
        if not TEST_DB:
            pytest.skip("set TEST_DATABASE_URL to a throwaway Postgres database to run")
        import psycopg
        import storage
        with psycopg.connect(storage.clean_database_url(TEST_DB)) as conn:
            conn.execute("DROP TABLE IF EXISTS radar_store")
        monkeypatch.setattr(storage, "_table_ready", False)
        monkeypatch.setattr(config, "DATABASE_URL", TEST_DB)
    else:
        monkeypatch.setattr(config, "DATABASE_URL", "")
    from fastapi.testclient import TestClient
    import server
    return TestClient(server.app)


@pytest.mark.parametrize("title, expected", [
    ("FP&A Analyst", "FP&A analyst"),
    ("Senior FP & A Analyst", "Senior FP&A analyst"),
    ("fp&a analyst - EMEA", "FP&A analyst"),
    ("Financial Planning Analyst (Hybrid)", "Financial planning analyst"),
    ("Senior Finance Business Partner", "Finance business partner"),
    ("FP&A Manager", None),
    ("Accountant", None),
    ("Financial Planning Analysts Lead", None),  # whole words only
])
def test_match_title(title, expected):
    from scraper import match_title
    assert match_title(title, TERMS) == expected


def test_merge_dedupes_and_drops_old_jobs():
    from scraper import make_job, merge
    today = date(2026, 12, 21)
    a = make_job("linkedin", "FP&A Analyst", "Acme", "", "u1", "2026-12-20", None)
    dup = make_job("linkedin", "FP&A Analyst", "Acme", "", "u1?trk=x", "2026-12-19", None)
    old = make_job("linkedin", "FP&A Analyst", "Old Co", "", "u2", "2026-11-20", None)
    other = make_job("glassdoor", "Accountant", "Acme", "", "u3", "2026-12-20", None)
    result = merge([old, other], [a, dup], today, TERMS)
    assert [j["url"] for j in result] == ["u1"]


def test_full_flow(client):
    assert client.get("/api/terms").json()["terms"] == TERMS

    import scraper
    scraper.refresh(demo=True)
    jobs = client.get("/api/jobs").json()["jobs"]
    titles = {j["title"] for j in jobs}
    assert "FP&A Manager" not in titles and "Accountant" not in titles
    assert len(jobs) == 9

    job = jobs[0]
    assert client.post("/api/applied", json={"job_id": job["id"]}).status_code == 201
    assert job["id"] not in {j["id"] for j in client.get("/api/jobs").json()["jobs"]}
    applied = client.get("/api/applied").json()["applied"]
    assert applied[0]["id"] == job["id"] and applied[0]["status"] == "Applied"

    r = client.patch(f"/api/applied/{job['id']}", json={"status": "Interviewing", "notes": "HR call"})
    assert r.json()["status"] == "Interviewing"
    assert client.patch(f"/api/applied/{job['id']}", json={"status": "Bogus"}).status_code == 400

    assert client.delete(f"/api/applied/{job['id']}").status_code == 204
    assert len(client.get("/api/jobs").json()["jobs"]) == 9


def test_terms_editing(client):
    import scraper
    scraper.refresh(demo=True)
    r = client.put("/api/terms", json={"terms": ["FP&A analyst", " fp & a  analyst ", "FP&A Manager"]})
    assert r.json()["terms"] == ["FP&A analyst", "FP&A Manager"]
    # Removed terms hide their jobs at once; new terms take effect on the next run.
    titles = {j["title"] for j in client.get("/api/jobs").json()["jobs"]}
    assert "Financial Planning Analyst" not in titles
    scraper.refresh(demo=True)
    titles = {j["title"] for j in client.get("/api/jobs").json()["jobs"]}
    assert "FP&A Manager" in titles
    assert client.put("/api/terms", json={"terms": ["  "]}).status_code == 400


def test_password(client, monkeypatch):
    monkeypatch.setattr(config, "PASSWORD", "s3cret")
    r = client.get("/api/jobs")
    assert r.status_code == 401 and "Basic" in r.headers["www-authenticate"]
    assert client.get("/api/jobs", auth=("anyone", "wrong")).status_code == 401
    assert client.get("/api/jobs", auth=("anyone", "s3cret")).status_code == 200
    assert client.get("/healthz").status_code == 200  # host health check stays open


def test_demo_can_be_turned_off(client, monkeypatch):
    monkeypatch.setattr(config, "ALLOW_DEMO", False)
    assert client.post("/api/scrape", json={"demo": True}).status_code == 403
    assert client.get("/api/jobs").json()["demo_allowed"] is False


@pytest.mark.parametrize("raw", [
    "postgresql://u:p@h/db?sslmode=require",
    "  psql 'postgresql://u:p@h/db?sslmode=require'  ",
    'DATABASE_URL="postgresql://u:p@h/db?sslmode=require"',
    "postgres://u:p@h/db?sslmode=require",
])
def test_clean_database_url(raw):
    import storage
    assert storage.clean_database_url(raw) == "postgresql://u:p@h/db?sslmode=require"


def test_database_errors_are_shown_without_password(client, monkeypatch):
    monkeypatch.setattr(config, "DATABASE_URL", "postgresql://user:s3cretpw@127.0.0.1:1/db?connect_timeout=2")
    r = client.get("/api/jobs")
    assert r.status_code == 503
    assert "Can't connect to the database" in r.json()["detail"]
    assert "s3cretpw" not in r.text
    monkeypatch.setattr(config, "DATABASE_URL", "neondb_owner:pw@host")
    assert "should start with postgresql://" in client.get("/api/jobs").json()["detail"]


def test_parse_ago():
    from datetime import datetime, timedelta, timezone
    from scraper import parse_ago
    now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    assert parse_ago("2 minutes ago", now) == now - timedelta(minutes=2)
    assert parse_ago("1 hour ago", now) == now - timedelta(hours=1)
    assert parse_ago("Reposted 4 hours ago", now) == now - timedelta(hours=4)
    assert parse_ago("Just now", now) == now
    assert parse_ago("3 days ago", now) is None   # the date already says this
    assert parse_ago("", now) is None


def test_linkedin_card_time_is_captured():
    from bs4 import BeautifulSoup
    from jobspy.linkedin import LinkedIn
    import scraper
    scraper._capture_linkedin_ago()
    card = BeautifulSoup(
        '<div class="base-search-card" data-entity-urn="urn:li:jobPosting:123">'
        '<h3 class="base-search-card__title">FP&amp;A Analyst</h3>'
        '<h4 class="base-search-card__subtitle"><a href="https://x">Acme</a></h4>'
        '<span class="job-search-card__location">Tel Aviv, Israel</span>'
        '<time class="job-search-card__listdate--new" datetime="2026-12-21">15 minutes ago</time>'
        '</div>', "html.parser").div

    class Input:
        fetch_description = False

    li = LinkedIn()
    li.scraper_input = Input()
    post = li._process_job(card, "123")
    assert scraper._LINKEDIN_AGO[post.job_url] == "15 minutes ago"


def test_merge_keeps_exact_time_from_earlier_scrape():
    from scraper import make_job, merge
    today = date(2026, 12, 21)
    first = make_job("linkedin", "FP&A Analyst", "Acme", "", "u1", "2026-12-20", None,
                     posted_at="2026-12-20T09:30:00+00:00")
    later = make_job("linkedin", "FP&A Analyst", "Acme", "", "u1", "2026-12-20", None)
    [job] = merge([first], [later], today, TERMS)
    assert job["posted_at"] == "2026-12-20T09:30:00+00:00"


def test_three_week_window():
    from scraper import make_job, merge
    today = date(2026, 12, 21)
    two_weeks = make_job("linkedin", "FP&A Analyst", "A", "", "u1", "2026-12-07", None)
    four_weeks = make_job("linkedin", "FP&A Analyst", "B", "", "u2", "2026-11-23", None)
    assert [j["url"] for j in merge([], [two_weeks, four_weeks], today, TERMS)] == ["u1"]
