import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api.js'
import { SOURCE_LABEL, formatDateTime, postedAgo, postedTime, postedTitle } from './format.js'
import TermsEditor from './TermsEditor.jsx'

export default function RadarTab({ board, onReload, onApply, onError }) {
  const [source, setSource] = useState('all')
  const [term, setTerm] = useState('all')
  const [query, setQuery] = useState('')
  const [showTerms, setShowTerms] = useState(false)
  const [now, setNow] = useState(Date.now())

  // Keep "5 minutes ago" accurate while the page stays open.
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 60000)
    return () => clearInterval(t)
  }, [])

  const jobs = board?.jobs ?? []
  const terms = board?.terms ?? []

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase()
    return jobs
      .filter((j) => source === 'all' || j.source === source)
      .filter((j) => term === 'all' || j.matched === term)
      .filter((j) => !q || `${j.title} ${j.company} ${j.location}`.toLowerCase().includes(q))
      .sort((a, b) => postedTime(b) - postedTime(a))
  }, [jobs, source, term, query])

  // If the selected term was removed, fall back to "all".
  useEffect(() => { if (term !== 'all' && !terms.includes(term)) setTerm('all') }, [terms, term])

  return (
    <section>
      <ScrapeBar board={board} onDone={onReload} onError={onError}
                 showTerms={showTerms} onToggleTerms={() => setShowTerms((s) => !s)} />

      {showTerms && <TermsEditor onSaved={onReload} onError={onError} />}

      <div className="pr-filters">
        <div className="pr-chips" aria-label="Role">
          <Chip on={term === 'all'} onClick={() => setTerm('all')}>All roles</Chip>
          {terms.map((t) => (
            <Chip key={t} on={term === t} onClick={() => setTerm(t)}>
              {t} <span className="pr-chip-n">{jobs.filter((j) => j.matched === t).length}</span>
            </Chip>
          ))}
        </div>
        <div className="pr-filter-row">
          <select value={source} onChange={(e) => setSource(e.target.value)} aria-label="Source">
            <option value="all">All sources</option>
            <option value="linkedin">LinkedIn</option>
            <option value="glassdoor">Glassdoor</option>
          </select>
          <input type="search" placeholder="Filter by title, company or city" value={query}
                 onChange={(e) => setQuery(e.target.value)} />
        </div>
      </div>

      {!board ? (
        <p className="pr-empty">Loading…</p>
      ) : visible.length === 0 ? (
        <div className="pr-empty">
          {jobs.length === 0
            ? <>No jobs yet. Press <b>Run scraper now</b> to search LinkedIn and Glassdoor (it takes a few minutes).</>
            : 'No jobs match these filters.'}
        </div>
      ) : (
        <ul className="pr-list">
          {visible.map((job) => <JobCard key={job.id} job={job} now={now} onApply={onApply} />)}
        </ul>
      )}
    </section>
  )
}

function Chip({ on, onClick, children }) {
  return <button className={`pr-chip${on ? ' on' : ''}`} aria-pressed={on} onClick={onClick}>{children}</button>
}

function JobCard({ job, now, onApply }) {
  return (
    <li className="pr-card">
      {/* The title link stretches over the whole card, so a click anywhere opens the posting. */}
      <a className="pr-card-link" href={job.url} target="_blank" rel="noopener noreferrer">
        <span className={`pr-src pr-src-${job.source}`}>{SOURCE_LABEL[job.source] ?? job.source}</span>
        <h3>{job.title}</h3>
      </a>
      <p className="pr-card-meta">
        <b>{job.company || 'Unknown company'}</b>
        {job.location && <> · {job.location}</>}
      </p>
      <p className="pr-card-meta pr-muted">
        <span className="pr-posted" title={postedTitle(job)}>Posted {postedAgo(job, now)}</span>
        {' '}· matched “{job.matched}”
      </p>
      <button className="pr-btn pr-apply" onClick={() => onApply(job)}>✓ I applied</button>
    </li>
  )
}

function ScrapeBar({ board, onDone, onError, showTerms, onToggleTerms }) {
  const [run, setRun] = useState(null)
  const timer = useRef(null)

  function poll() {
    api.scrapeStatus().then((s) => {
      setRun(s)
      if (s.running) {
        timer.current = setTimeout(poll, 2000)
      } else {
        if (s.error) onError(`Scraper failed: ${s.error}`)
        onDone()
      }
    }).catch((e) => onError(e.message))
  }

  // Pick up a run that is already going (e.g. started from another tab).
  useEffect(() => {
    api.scrapeStatus().then((s) => { setRun(s); if (s.running) poll() }).catch(() => {})
    return () => clearTimeout(timer.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function start(demo) {
    try {
      setRun(await api.startScrape(demo))
      clearTimeout(timer.current)
      timer.current = setTimeout(poll, 1000)
    } catch (e) { onError(e.message) }
  }

  const running = run?.running
  const sources = Object.entries(board?.sources ?? {})

  return (
    <div className="pr-scrapebar">
      <div className="pr-scrape-actions">
        <button className="pr-btn pr-primary" onClick={() => start(false)} disabled={running}>
          {running ? <><span className="pr-spin" aria-hidden /> Scraping…</> : '↻ Run scraper now'}
        </button>
        <button className="pr-btn" onClick={onToggleTerms} aria-expanded={showTerms}>
          ✎ Edit Items
        </button>
        {board?.demo_allowed && (
          <button className="pr-link" onClick={() => start(true)} disabled={running}
                  title="Fill the board with made-up sample jobs, without going online">
            Load demo data
          </button>
        )}
      </div>
      <div className="pr-scrape-info pr-muted">
        {running
          ? `Searching LinkedIn and Glassdoor for every term. This can take a few minutes.`
          : board?.updated_at ? `Last run ${formatDateTime(board.updated_at)}` : 'Not run yet'}
        {!running && board?.auto_scrape_hours > 0 && (
          <span>· updates automatically every {board.auto_scrape_hours} hours</span>
        )}
        {!running && sources.map(([site, s]) => (
          <span key={site} className={`pr-status ${s.ok ? 'ok' : 'bad'}`} title={s.error || ''}>
            {SOURCE_LABEL[site] ?? site}: {s.ok ? `${s.count} found` : 'failed'}{s.demo ? ' (demo)' : ''}
          </span>
        ))}
      </div>
    </div>
  )
}
