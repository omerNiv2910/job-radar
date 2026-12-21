export const SOURCE_LABEL = { linkedin: 'LinkedIn', glassdoor: 'Glassdoor' }

export function daysAgo(isoDate) {
  if (!isoDate) return 'date unknown'
  const today = new Date(); today.setHours(0, 0, 0, 0)
  const d = new Date(`${isoDate.slice(0, 10)}T00:00:00`)
  const n = Math.round((today - d) / 86400000)
  if (n <= 0) return 'today'
  if (n === 1) return 'yesterday'
  return `${n} days ago`
}

export function formatDateTime(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

export function formatDate(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleDateString(undefined, { dateStyle: 'medium' })
}

const plural = (n, unit) => `${n} ${unit}${n === 1 ? '' : 's'} ago`

// "4 minutes ago", "3 hours ago" when the site gave an exact time (LinkedIn),
// otherwise "today" / "2 days ago" from the posting date (Glassdoor gives days only).
export function postedAgo(job, now = Date.now()) {
  if (job.posted_at) {
    const mins = Math.floor((now - Date.parse(job.posted_at)) / 60000)
    if (mins < 1) return 'just now'
    if (mins < 60) return plural(mins, 'minute')
    if (mins < 24 * 60) return plural(Math.floor(mins / 60), 'hour')
  }
  return daysAgo(job.date_posted)
}

export function postedTitle(job) {
  if (job.posted_at) return new Date(job.posted_at).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
  if (job.date_posted) return formatDate(`${job.date_posted}T00:00:00`)
  return ''
}

export const postedTime = (job) =>
  job.posted_at ? Date.parse(job.posted_at) : job.date_posted ? Date.parse(`${job.date_posted}T12:00:00`) : 0
