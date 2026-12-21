const CACHE = 'nisdas-shell-v2'
const SHELL = ['/', '/index.html', '/offline.html', '/manifest.webmanifest', '/img/app-logo.png', '/img/icon-192.png', '/img/icon-512.png']

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).catch(() => {}))
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  )
})

self.addEventListener('fetch', (event) => {
  const req = event.request
  if (req.method !== 'GET') return
  const url = new URL(req.url)
  if (url.origin !== self.location.origin) return
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/media/') || url.pathname.startsWith('/admin/')) return
  event.respondWith(
    fetch(req).then((res) => {
      if (res && res.ok && res.type === 'basic') {
        const copy = res.clone()
        caches.open(CACHE).then((cache) => cache.put(req, copy)).catch(() => {})
      }
      return res
    }).catch(() => caches.match(req).then((hit) => {
      if (hit) return hit
      // A page load with no connection: the cached app shell if there is
      // one, otherwise a plain "you are offline" page.
      if (req.mode === 'navigate') {
        return caches.match('/index.html').then((shell) => shell || caches.match('/offline.html'))
      }
      return Response.error()
    }))
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const target = (event.notification.data && event.notification.data.url) || '/portal'
  event.waitUntil(clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
    const existing = list.find((c) => 'focus' in c)
    if (existing) { existing.navigate(target); return existing.focus() }
    return clients.openWindow(target)
  }))
})

self.addEventListener('push', (event) => {
  let payload = { title: 'NISDAS', body: '', url: '/portal', kind: 'general' }
  try {
    if (event.data) payload = { ...payload, ...event.data.json() }
  } catch {
    if (event.data) payload.body = event.data.text()
  }
  event.waitUntil(
    self.registration.showNotification(payload.title || 'NISDAS', {
      body: payload.body || '',
      icon: '/img/app-logo.png',
      badge: '/img/app-logo.png',
      tag: `nisdas-${payload.kind || 'general'}-${Date.now()}`,
      data: { url: payload.url || '/portal' },
    })
  )
})
