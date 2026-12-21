# Positions Radar

A job board that collects **FP&A / financial planning** roles posted on **LinkedIn** and **Glassdoor** in the last 7 days, plus a tracker for the jobs you applied to.

- **Radar tab**: matching jobs. Click a job to open its posting on LinkedIn/Glassdoor. Press **✓ I applied** to move it to the Applied tab.
- **Applied tab**: every job you applied to, with a status (Applied, Interviewing, Offer, Rejected, Withdrawn), notes, and an *Undo* that puts it back on the Radar.
- **Run scraper now**: fetches fresh jobs on demand (also runnable from the command line).
- **Search terms**: add or remove the job titles to look for. Saved for every later run.

A job is shown only if its **title** contains one of the search terms (case-insensitive; `FP & A` = `FP&A`). The starting terms are:
`FP&A analyst`, `Senior FP&A analyst`, `Financial planning analyst`, `Finance business partner`.

Stack: Python (FastAPI + [JobSpy](https://github.com/speedyapply/JobSpy) for scraping), React + JavaScript (Vite).

## Setup

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cd ../frontend
npm install
npm run build
```

## Run

```bash
cd backend
uvicorn server:app --port 8000
```

Open http://localhost:8000 and press **Run scraper now** (a run takes a few minutes: each term is searched on each site).
No network yet? **Load demo data** fills the board with made-up jobs so you can try it.

While working on the UI, run `npm run dev` in `frontend/` as well and open http://localhost:5173 (it forwards `/api` to port 8000).

## Run the scraper from the command line

```bash
cd backend
python scraper.py                                # scrape with the saved terms
python scraper.py --term "Budget analyst"        # one-off search, terms not saved
python scraper.py --add-term "Budget analyst"    # save a new term, then scrape
python scraper.py --remove-term "Finance business partner"
python scraper.py --list-terms
python scraper.py --demo                         # sample jobs, no network
```

To scrape automatically, schedule `python scraper.py` with cron (macOS/Linux) or Task Scheduler (Windows), e.g. every morning:
`0 8 * * * cd /path/to/job-radar/backend && .venv/bin/python scraper.py`

## Settings

Environment variables (see `backend/config.py`):

| Variable | Default | Meaning |
|---|---|---|
| `RADAR_LOCATION` | `Israel` | Where to search (e.g. `Tel Aviv`, `London`) |
| `RADAR_GLASSDOOR_COUNTRY` | `usa` | Which Glassdoor site to search through. Glassdoor has no Israeli site, so glassdoor.com is used with the location above |
| `RADAR_MAX_AGE_DAYS` | `7` | Only jobs posted in the last N days |
| `RADAR_RESULTS_PER_SEARCH` | `50` | Results per site, per term |
| `RADAR_SITES` | `linkedin,glassdoor` | Which sites to scrape |
| `RADAR_PAUSE_SECONDS` | `4` | Pause between searches, to avoid rate limits |

Data is saved as JSON in `backend/data/` (`jobs.json`, `applied.json`, `settings.json`).

## Notes

- LinkedIn and Glassdoor don't offer a public jobs API; JobSpy reads their public job search pages. Glassdoor often blocks automated requests (it refused every request from a cloud server in testing; a home connection has a better chance). LinkedIn may rate-limit if you run the scraper many times in a row. When a site fails, the board shows it in red (hover for the reason) and keeps the jobs from earlier runs.
- Removing a search term hides its jobs right away; after adding a term, run the scraper to fetch its jobs.

## Tests

```bash
cd backend && pytest
```
