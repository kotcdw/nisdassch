/**
 * Chart colours for the analytics dashboards. Categorical slots are always
 * handed out in this fixed order (validated for colour-blind separation);
 * anything past the last slot is folded into "Other", never a new colour.
 */
export const SERIES = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2']
export const OTHER = '#9aa4b8'

export interface Pt { name: string; value: number; [k: string]: any }

/** Keep at most SERIES.length slices: the rest become one "Other" slice. */
export function fold(points: Pt[], max = SERIES.length): Pt[] {
  const pts = (points || []).filter(p => Number(p.value) > 0)
  if (pts.length <= max) return pts
  const keep = pts.slice(0, max - 1)
  const rest = pts.slice(max - 1).reduce((s, p) => s + Number(p.value), 0)
  return [...keep, { name: 'Other', value: rest }]
}
export const colorAt = (i: number, name?: string) => (name === 'Other' ? OTHER : SERIES[i % SERIES.length])

export const money = (n: number | null | undefined) =>
  'GH₵ ' + Number(n || 0).toLocaleString('en-GH', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
export const moneyShort = (n: number) => {
  const a = Math.abs(n)
  if (a >= 1_000_000) return `₵${(n / 1_000_000).toFixed(1)}m`
  if (a >= 1000) return `₵${(n / 1000).toFixed(a >= 100000 ? 0 : 1)}k`
  return `₵${Math.round(n)}`
}
export const count = (n: number | null | undefined) => Number(n || 0).toLocaleString('en-GH')
