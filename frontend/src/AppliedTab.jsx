import { useMemo, useState } from 'react'
import { SOURCE_LABEL, formatDate } from './format.js'

export default function AppliedTab({ items, statuses, onUpdate, onUnapply }) {
  const [filter, setFilter] = useState('all')

  const counts = useMemo(() => {
    const c = Object.fromEntries(statuses.map((s) => [s, 0]))
    items.forEach((a) => { c[a.status] = (c[a.status] ?? 0) + 1 })
    return c
  }, [items, statuses])

  const visible = filter === 'all' ? items : items.filter((a) => a.status === filter)

  if (items.length === 0) {
    return (
      <div className="pr-empty">
        Nothing here yet. On the Radar tab, press <b>✓ I applied</b> on a job to track it here.
      </div>
    )
  }

  return (
    <section>
      <div className="pr-stats">
        <button className={`pr-stat${filter === 'all' ? ' on' : ''}`} onClick={() => setFilter('all')}>
          <span className="pr-stat-n">{items.length}</span>All
        </button>
        {statuses.map((s) => (
          <button key={s} className={`pr-stat st-${s.toLowerCase()}${filter === s ? ' on' : ''}`}
                  onClick={() => setFilter(s)}>
            <span className="pr-stat-n">{counts[s]}</span>{s}
          </button>
        ))}
      </div>

      <ul className="pr-list">
        {visible.map((a) => (
          <AppliedRow key={a.id} item={a} statuses={statuses} onUpdate={onUpdate} onUnapply={onUnapply} />
        ))}
      </ul>
    </section>
  )
}

function AppliedRow({ item, statuses, onUpdate, onUnapply }) {
  const [notes, setNotes] = useState(item.notes || '')

  return (
    <li className="pr-card pr-applied">
      <div className="pr-applied-main">
        <a className="pr-title-link" href={item.url} target="_blank" rel="noopener noreferrer">
          <span className={`pr-src pr-src-${item.source}`}>{SOURCE_LABEL[item.source] ?? item.source}</span>
          <h3>{item.title} <span aria-hidden>↗</span></h3>
        </a>
        <p className="pr-card-meta"><b>{item.company}</b>{item.location && <> · {item.location}</>}</p>
        <p className="pr-card-meta pr-muted">Applied {formatDate(item.applied_at)}</p>
        <textarea className="pr-notes" rows={2} placeholder="Notes (contact, next step, interview date…)"
                  value={notes} onChange={(e) => setNotes(e.target.value)}
                  onBlur={() => notes !== (item.notes || '') && onUpdate(item, { notes })} />
      </div>
      <div className="pr-applied-side">
        <select className={`pr-status-select st-${item.status.toLowerCase()}`} value={item.status}
                aria-label="Status" onChange={(e) => onUpdate(item, { status: e.target.value })}>
          {statuses.map((s) => <option key={s}>{s}</option>)}
        </select>
        <button className="pr-link" onClick={() => onUnapply(item)} title="Move back to the Radar tab">
          Undo – back to Radar
        </button>
      </div>
    </li>
  )
}
