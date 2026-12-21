import { reactive } from 'vue'
type T = { id: number; text: string; type: 'info' | 'success' | 'error' }
const state = reactive<{ items: T[] }>({ items: [] })
let n = 0
export function useToast() {
  const push = (text: string, type: T['type'] = 'info', ms = 3500) => {
    const id = ++n; state.items.push({ id, text, type }); setTimeout(() => dismiss(id), ms)
  }
  const dismiss = (id: number) => { const i = state.items.findIndex(t => t.id === id); if (i >= 0) state.items.splice(i, 1) }
  return { items: state.items, push, dismiss, success: (t: string) => push(t, 'success'), error: (t: string) => push(t, 'error', 5000) }
}
function _statusMessage(status: number | undefined, fallback: string) {
  if (!status) return fallback
  if (status === 400) return 'The server rejected the request. Check the details and try again.'
  if (status === 401) return 'Your sign-in has expired. Sign in again.'
  if (status === 403) return "You don't have permission to do that. If you were just signed in, sign in again."
  if (status === 404) return 'This feature is not on the server yet. Restart NISDAS (double-click "Start NISDAS") so the server loads the latest update.'
  if (status === 409) return 'That change conflicts with the latest version. Reload the page and try again.'
  if (status === 413) return 'The file or data you sent is too large.'
  if (status === 429) return 'Too many attempts in a short time. Wait a minute and try again.'
  if (status >= 500) return `The server had a problem (error ${status}). Try again; if it keeps happening, restart NISDAS.`
  return `The request could not be completed (error ${status}).`
}

export const errMsg = (e: any, fallback = 'Something went wrong.') => {
  const status = e?.response?.status
  const d = e?.response?.data
  if (!d) {
    if (status) return _statusMessage(status, fallback)
    if (e?.code === 'ECONNABORTED') return 'The server took too long to reply. Check your connection and try again.'
    if (e?.message?.includes('Network Error')) return 'Could not reach the server. Check your connection and try again.'
    return e?.message || fallback
  }
  if (typeof d === 'string') {
    if (/^\s*</.test(d) || /<html/i.test(d)) return _statusMessage(status, fallback)
    return d.length > 300 ? d.slice(0, 300) + '…' : d
  }
  if (d.detail) return d.detail
  const first = Object.entries(d)[0]
  if (first) { const [k, v] = first; return `${k.replace(/_/g, ' ')}: ${Array.isArray(v) ? v[0] : v}` }
  return _statusMessage(status, fallback)
}
