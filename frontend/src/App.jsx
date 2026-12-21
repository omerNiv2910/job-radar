import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import RadarTab from './RadarTab.jsx'
import AppliedTab from './AppliedTab.jsx'

const windowText = (days) =>
  days % 7 === 0 ? `last ${days / 7 === 1 ? 'week' : `${days / 7} weeks`}` : `last ${days} days`

export default function App() {
  const [tab, setTab] = useState('radar')
  const [board, setBoard] = useState(null)       // /api/jobs payload
  const [applied, setApplied] = useState([])
  const [statuses, setStatuses] = useState([])
  const [error, setError] = useState(null)

  const loadBoard = useCallback(() =>
    api.jobs().then(setBoard).catch((e) => setError(e.message)), [])
  const loadApplied = useCallback(() =>
    api.applied().then((r) => { setApplied(r.applied); setStatuses(r.statuses) })
      .catch((e) => setError(e.message)), [])

  useEffect(() => { loadBoard(); loadApplied() }, [loadBoard, loadApplied])

  async function markApplied(job) {
    // Optimistic: take it off the board right away.
    setBoard((b) => ({ ...b, jobs: b.jobs.filter((j) => j.id !== job.id) }))
    try {
      await api.markApplied(job.id)
      await loadApplied()
    } catch (e) {
      setError(e.message)
      loadBoard()
    }
  }

  async function unapply(job) {
    setApplied((list) => list.filter((a) => a.id !== job.id))
    try { await api.unapply(job.id) } catch (e) { setError(e.message); loadApplied() }
    loadBoard()
  }

  async function updateApplied(job, patch) {
    setApplied((list) => list.map((a) => (a.id === job.id ? { ...a, ...patch } : a)))
    try { await api.updateApplied(job.id, patch) } catch (e) { setError(e.message); loadApplied() }
  }

  const boardCount = board?.jobs.length ?? 0

  return (
    <div className="pr">
      <header className="pr-header">
        <div className="pr-brand">
          <span className="pr-logo" aria-hidden>◎</span>
          <div>
            <h1>Positions Radar</h1>
            <p className="pr-muted">
              LinkedIn + Glassdoor · {windowText(board?.max_age_days ?? 21)}
              {board?.location ? ` · ${board.location}` : ''}
            </p>
          </div>
        </div>
        <nav className="pr-tabs" role="tablist">
          <button role="tab" aria-selected={tab === 'radar'} className={tab === 'radar' ? 'on' : ''}
                  onClick={() => setTab('radar')}>
            Radar <span className="pr-count">{boardCount}</span>
          </button>
          <button role="tab" aria-selected={tab === 'applied'} className={tab === 'applied' ? 'on' : ''}
                  onClick={() => setTab('applied')}>
            Applied <span className="pr-count">{applied.length}</span>
          </button>
        </nav>
      </header>

      {error && (
        <div className="pr-alert" role="alert">
          {error} <button className="pr-link" onClick={() => setError(null)}>Dismiss</button>
        </div>
      )}

      <main>
        {tab === 'radar'
          ? <RadarTab board={board} onReload={loadBoard} onApply={markApplied} onError={setError} />
          : <AppliedTab items={applied} statuses={statuses} onUpdate={updateApplied} onUnapply={unapply} />}
      </main>
    </div>
  )
}
