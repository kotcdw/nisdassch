/**
 * NISDAS walkthrough engine.
 *  - A tour is a short list of steps, each anchored to a [data-tour="key"] element (or none = centred card).
 *  - Steps can be passive (Next) or interactive (advance when the user clicks the highlighted element).
 *  - Completion is stored per user + tour + version so a changed tour shows again once.
 */
import { computed, reactive, readonly } from 'vue'

export interface TourStep {
  target?: string              // data-tour key; omit for a centred welcome card
  title: string
  body: string
  placement?: 'top' | 'bottom' | 'left' | 'right' | 'auto'
  action?: 'click'             // interactive: wait for a click on the target
  actionLabel?: string         // e.g. "Click Add student"
  optional?: boolean           // skip silently if the target is not on the page
}
export interface Tour {
  id: string
  title: string
  version: number
  route: string
  steps: TourStep[]
  autoStart?: boolean
  /** Short one-line summary of the tour. */
  description?: string
  /** Library grouping: Start here, Students, Academics, Finance, Communication, Administration. */
  area?: string
  /** Font Awesome icon name, e.g. "users". */
  icon?: string
  /** Rough duration in minutes. */
  minutes?: number
}

const registry = new Map<string, Tour>()
export function registerTours(tours: Tour[]) { for (const t of tours) registry.set(t.id, t) }
export const tourForRoute = (path: string) => [...registry.values()].find(t => t.route === path || (t.route.endsWith('*') && path.startsWith(t.route.slice(0, -1))))

const state = reactive({ active: null as Tour | null, index: 0, userKey: 'anon', steps: [] as TourStep[] })
const key = (t: Tour) => `nisdas.tour.${state.userKey}.${t.id}`
export const seen = (t: Tour) => { try { return Number(localStorage.getItem(key(t)) || 0) >= t.version } catch { return true } }
const markSeen = (t: Tour) => { try { localStorage.setItem(key(t), String(t.version)) } catch {} }

export function setTourUser(id: string | number | null | undefined) { state.userKey = String(id ?? 'anon') }

/** Steps whose target is missing are dropped (optional) or kept if required (engine will wait briefly). */
function resolveSteps(t: Tour) {
  return t.steps.filter(s => !s.target || !s.optional || document.querySelector(`[data-tour="${s.target}"]`))
}
export function startTour(t: Tour, fromStep = 0) { state.active = t; state.steps = resolveSteps(t); state.index = Math.min(fromStep, state.steps.length - 1) }
export function startTourById(id: string) { const t = registry.get(id); if (t) startTour(t) }
export function next() { if (!state.active) return; if (state.index < state.steps.length - 1) state.index++; else finish() }
export function back() { if (state.index > 0) state.index-- }
export function finish() { if (state.active) markSeen(state.active); state.active = null; state.index = 0 }
export function skip() { finish() }
export function resetAll() { try { for (const k of Object.keys(localStorage)) if (k.startsWith(`nisdas.tour.${state.userKey}.`)) localStorage.removeItem(k) } catch {} }
export function maybeAutoStart(path: string, delay = 700) {
  const t = tourForRoute(path)
  if (!t || t.autoStart === false || seen(t) || state.active) return
  window.setTimeout(() => { if (!state.active && location.pathname === path) startTour(t) }, delay)
}
export const tour = readonly(state)
export const currentStep = computed(() => state.active ? state.steps[state.index] : null)
export const allTours = () => [...registry.values()]
