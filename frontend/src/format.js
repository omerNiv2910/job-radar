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
