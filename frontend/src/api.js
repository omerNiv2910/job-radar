async function request(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  })
  if (!res.ok) {
    let detail = res.statusText
    try { detail = (await res.json()).detail || detail } catch { /* not JSON */ }
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return res.status === 204 ? null : res.json()
}

export const api = {
  jobs: () => request('/jobs'),
  startScrape: (demo = false) => request('/scrape', { method: 'POST', body: { demo } }),
  scrapeStatus: () => request('/scrape/status'),
  terms: () => request('/terms'),
  saveTerms: (terms) => request('/terms', { method: 'PUT', body: { terms } }),
  applied: () => request('/applied'),
  markApplied: (jobId) => request('/applied', { method: 'POST', body: { job_id: jobId } }),
  updateApplied: (jobId, patch) => request(`/applied/${jobId}`, { method: 'PATCH', body: patch }),
  unapply: (jobId) => request(`/applied/${jobId}`, { method: 'DELETE' }),
}
