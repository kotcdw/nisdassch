<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '@/lib/api'
import { rows, fmtDateTime } from '@/lib/format'
import { useToast } from '@/lib/toast'

const toast = useToast()

const open = ref(false)
const items = ref<any[]>([])
const unread = ref(0)
let timer: number | undefined

async function load() {
  try {
    const { data } = await api.get('/notifications/?page_size=20')
    items.value = rows(data)
    unread.value = items.value.filter((n: any) => !n.read_at).length
    notifyBrowser()
  } catch { /* silent — bell is auxiliary */ }
}

function notifyBrowser() {
  if (!('Notification' in window) || Notification.permission !== 'granted') return
  const fresh = items.value.filter((n: any) => !n.read_at && !seen.has(n.id))
  fresh.forEach((n: any) => {
    seen.add(n.id)
    try { new Notification(n.title, { body: n.body || '', icon: '/img/app-logo.png', tag: `nisdas-${n.id}` }) } catch { /* ignore */ }
  })
  items.value.forEach((n: any) => seen.add(n.id))
}
const seen = new Set<number>()
const canPush = ref(false)
const pushGranted = ref(false)
onMounted(() => {
  canPush.value = typeof window !== 'undefined' && 'Notification' in window
  pushGranted.value = canPush.value && Notification.permission === 'granted'
  if (pushGranted.value) syncPushSubscription(false)
})

function urlBase64ToUint8Array(base64String: string) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4)
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/')
  const raw = window.atob(base64)
  const out = new Uint8Array(raw.length)
  for (let i = 0; i < raw.length; ++i) out[i] = raw.charCodeAt(i)
  return out
}

async function syncPushSubscription(showToast = false) {
  try {
    if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
      if (showToast) toast.error('This browser does not support Web Push.')
      return false
    }
    const { data: keyData } = await api.get('/push/key/')
    if (!keyData.public_key) { if (showToast) toast.error('Push notifications are not configured.'); return false }
    const reg = await navigator.serviceWorker.ready
    let sub = await reg.pushManager.getSubscription()
    if (!sub) {
      sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(keyData.public_key),
      })
    }
    await api.post('/push/subscribe/', sub.toJSON())
    pushGranted.value = true
    if (showToast) toast.success('Web Push notifications enabled on this device.')
    return true
  } catch (e) {
    if (showToast) toast.error('Could not enable Web Push. Check browser permissions.')
    return false
  }
}

async function enablePush() {
  if (!canPush.value) return
  try {
    const permission = await Notification.requestPermission()
    pushGranted.value = permission === 'granted'
    if (permission === 'granted') await syncPushSubscription(true)
  } catch { /* ignore */ }
}

async function sendTestPush() {
  try {
    const { data } = await api.post('/push/test/')
    if (data.sent > 0) toast.success(`Test notification sent to ${data.sent} device(s).`)
    else toast.error('No active push subscription — enable Web Push first.')
  } catch { toast.error('Could not send the test notification.') }
}

async function markRead(n: any) {
  if (n.read_at) return
  n.read_at = new Date().toISOString()
  unread.value = Math.max(0, unread.value - 1)
  try { await api.post(`/notifications/${n.id}/read/`) } catch { /* ignore */ }
}
async function markAll() {
  try {
    await api.post('/notifications/read_all/')
    items.value.forEach((n: any) => { n.read_at = n.read_at || new Date().toISOString() })
    unread.value = 0
  } catch { /* ignore */ }
}

onMounted(() => { load(); timer = window.setInterval(load, 60000) })
onBeforeUnmount(() => window.clearInterval(timer))
</script>

<template>
  <div class="bell-wrap" @click.outside="open = false">
    <button class="bell" :aria-label="`Notifications (${unread} unread)`" @click="open = !open; load()">
      <i class="fa-regular fa-bell"></i>
      <span v-if="unread" class="dot">{{ unread > 9 ? '9+' : unread }}</span>
    </button>
    <div v-if="open" class="panel">
      <header class="ph">
        <b>Notifications</b>
        <button v-if="unread" class="mark" @click="markAll">Mark all read</button>
      </header>
      <div v-if="!items.length" class="empty"><i class="fa-regular fa-bell-slash"></i> Nothing yet.</div>
      <ul v-else class="list">
        <li v-for="n in items.slice(0, 10)" :key="n.id" :class="{ unread: !n.read_at }" @click="markRead(n)">
          <span class="kind" :class="n.kind">{{ n.kind_display }}</span>
          <b>{{ n.title }}</b>
          <p>{{ n.body }}</p>
          <time>{{ fmtDateTime(n.created_at) }}</time>
        </li>
      </ul>
      <footer class="foot">
        <button v-if="canPush && !pushGranted" class="ui-btn ui-btn-ghost xs" @click="enablePush"><i class="fa-solid fa-bell"></i> Enable Web Push notifications</button>
        <button v-else-if="pushGranted" class="ui-btn ui-btn-ghost xs" @click="sendTestPush"><i class="fa-solid fa-paper-plane"></i> Send test push</button>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.bell-wrap { position: relative; }
.bell { position: relative; width: 40px; height: 40px; border-radius: 12px; border: 1px solid var(--nis-line); background: #fff; color: var(--nis-ink-2); cursor: pointer; font-size: 15px; }
.bell:hover { background: var(--nis-bg); color: var(--nis-navy); }
.dot { position: absolute; top: -4px; right: -4px; min-width: 17px; height: 17px; padding: 0 4px; border-radius: 999px; background: var(--nis-danger); color: #fff; font-size: 9.5px; font-weight: 800; display: grid; place-items: center; }
.panel { position: absolute; right: 0; top: 46px; width: 340px; max-height: 430px; overflow: hidden; background: #fff; border: 1px solid var(--nis-line); border-radius: 14px; box-shadow: 0 18px 44px rgba(18,31,92,.18); z-index: 60; display: flex; flex-direction: column; }
.ph { display: flex; justify-content: space-between; align-items: center; padding: 11px 14px; border-bottom: 1px solid var(--nis-line); }
.ph b { font-size: 13.5px; color: var(--nis-navy); }
.mark { border: 0; background: transparent; color: var(--nis-brand); font: inherit; font-size: 11.5px; font-weight: 700; cursor: pointer; }
.empty { padding: 26px 14px; text-align: center; color: var(--nis-muted); font-size: 12.5px; display: flex; flex-direction: column; gap: 6px; }
.empty i { font-size: 20px; color: #c3cad8; }
.list { list-style: none; overflow-y: auto; max-height: 330px; }
.list li { padding: 10px 14px; border-bottom: 1px solid var(--nis-line); cursor: pointer; display: flex; flex-direction: column; gap: 2px; }
.list li:hover { background: var(--nis-surface-2); }
.list li.unread { border-left: 3px solid var(--nis-brand); background: #f6f8ff; }
.list b { font-size: 12.5px; color: var(--nis-navy); }
.list p { font-size: 11.5px; color: var(--nis-muted); line-height: 1.35; margin: 0; }
.list time { font-size: 10px; color: var(--nis-placeholder); margin-top: 2px; }
.kind { align-self: flex-start; font-size: 9px; font-weight: 800; text-transform: uppercase; letter-spacing: .5px; color: var(--nis-brand); background: var(--nis-brand-soft); padding: 1px 6px; border-radius: 999px; }
.kind.fees { color: var(--nis-warning); background: var(--nis-warning-soft); }
.kind.attendance { color: var(--nis-green); background: var(--nis-green-soft); }
.foot { padding: 10px 14px; border-top: 1px solid var(--nis-line); }
.ui-btn.xs { height: 32px; font-size: 12px; padding: 0 10px; width: 100%; }
</style>
