export const ghs = (v: number | string | null | undefined, opts: { compact?: boolean } = {}) => {
  const n = Number(v ?? 0)
  if (opts.compact && Math.abs(n) >= 1000) return `GHS ${(n / 1000).toFixed(n >= 100000 ? 0 : 1)}k`
  return `GHS ${n.toLocaleString('en-GH', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}
export const fmtDate = (s?: string | null, o: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }) =>
  s ? new Date(s).toLocaleDateString('en-GB', o) : '—'
export const fmtDateTime = (s?: string | null) =>
  s ? new Date(s).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'
export const today = () => new Date().toISOString().slice(0, 10)
export const initials = (name = '') => {
  const p = name.trim().split(/\s+/).filter(Boolean)
  return p.length <= 1 ? (p[0] || '?').slice(0, 2).toUpperCase() : (p[0][0] + p[p.length - 1][0]).toUpperCase()
}
export const relDays = (s?: string | null) => {
  if (!s) return ''
  const d = Math.round((new Date(s).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86400000)
  if (d === 0) return 'Today'; if (d === 1) return 'Tomorrow'; if (d === -1) return 'Yesterday'
  return d > 0 ? `In ${d} days` : `${-d} days ago`
}
/** unwrap DRF pagination */
export const rows = <T = any>(data: any): T[] => (Array.isArray(data) ? data : data?.results ?? [])
export const termLabel = (t?: string | null) => ({ first: 'First Term', second: 'Second Term', third: 'Third Term' } as Record<string, string>)[String(t || '').toLowerCase()] || t || '—'
