import { useEffect, useState } from 'react'
import { api } from './api.js'

export default function TermsEditor({ onSaved, onError }) {
  const [terms, setTerms] = useState(null)
  const [saved, setSaved] = useState(null)
  const [defaults, setDefaults] = useState([])
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api.terms().then((r) => { setTerms(r.terms); setSaved(r.terms); setDefaults(r.defaults) })
      .catch((e) => onError(e.message))
  }, [onError])

  if (!terms) return <div className="pr-terms">Loading…</div>

  const norm = (s) => s.toLowerCase().replace(/\s*&\s*/g, '&').replace(/\s+/g, ' ').trim()
  const dirty = JSON.stringify(terms) !== JSON.stringify(saved)

  function add(e) {
    e.preventDefault()
    const t = draft.trim().replace(/\s+/g, ' ')
    if (t && !terms.some((x) => norm(x) === norm(t))) setTerms([...terms, t])
    setDraft('')
  }

  async function save() {
    setBusy(true)
    try {
      const r = await api.saveTerms(terms)
      setTerms(r.terms); setSaved(r.terms)
      onSaved()
    } catch (e) { onError(e.message) } finally { setBusy(false) }
  }

  return (
    <div className="pr-terms">
      <p className="pr-muted">
        A job is shown when its title contains one of these terms. The scraper searches for each one.
        After adding a term, press <b>Run scraper now</b> to fetch its jobs.
      </p>
      <ul className="pr-term-list">
        {terms.map((t) => (
          <li key={t} className="pr-term">
            {t}
            <button aria-label={`Remove ${t}`} onClick={() => setTerms(terms.filter((x) => x !== t))}
                    disabled={terms.length === 1} title={terms.length === 1 ? 'Keep at least one term' : 'Remove'}>×</button>
          </li>
        ))}
      </ul>
      <form className="pr-term-add" onSubmit={add}>
        <input value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={80}
               placeholder='Add a term, e.g. "Budget analyst"' />
        <button className="pr-btn" type="submit" disabled={!draft.trim()}>Add</button>
      </form>
      <div className="pr-term-actions">
        <button className="pr-btn pr-primary" onClick={save} disabled={!dirty || busy}>
          {busy ? 'Saving…' : 'Save terms'}
        </button>
        {dirty && <button className="pr-link" onClick={() => setTerms(saved)}>Cancel changes</button>}
        <button className="pr-link" onClick={() => setTerms(defaults)}>Reset to the original four</button>
      </div>
    </div>
  )
}
