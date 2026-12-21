/**
 * Progressive web app helpers: register the service worker, offer the
 * "Install app" button when the browser allows it, and say when a new
 * version has loaded in the background.
 */
import { reactive } from 'vue'

type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }> }

export const pwa = reactive({
  canInstall: false,
  installed: false,
  updateReady: false,
})

let deferred: InstallEvent | null = null

export function setupPwa() {
  if (typeof window === 'undefined') return
  pwa.installed = window.matchMedia?.('(display-mode: standalone)').matches || (navigator as any).standalone === true

  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault()
    deferred = e as InstallEvent
    pwa.canInstall = true
  })
  window.addEventListener('appinstalled', () => { deferred = null; pwa.canInstall = false; pwa.installed = true })

  if (!('serviceWorker' in navigator)) return
  const hadController = !!navigator.serviceWorker.controller
  navigator.serviceWorker.addEventListener('controllerchange', () => { if (hadController) pwa.updateReady = true })
  const register = () => navigator.serviceWorker.register('/sw.js').then((reg) => {
    // Look for a new version when the app comes back into view.
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') reg.update().catch(() => {}) })
  }).catch(() => {})
  if (document.readyState === 'complete') register()
  else window.addEventListener('load', register)
}

export async function installApp() {
  if (!deferred) return false
  await deferred.prompt()
  const { outcome } = await deferred.userChoice
  deferred = null
  pwa.canInstall = false
  return outcome === 'accepted'
}
