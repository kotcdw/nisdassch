<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '@/lib/api'
import { fmtDateTime } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { useAuthStore } from '@/stores/auth'

const toast = useToast()
const auth = useAuthStore()
const status = ref<any>(null); const backups = ref<any[]>([])
const loading = ref(true); const loadError = ref(''); const busy = ref(false); const downloading = ref('')

async function load() {
  loading.value = true; loadError.value = ''
  try {
    const [s, b] = await Promise.all([api.get('/system/status/'), api.get('/system/backups/')])
    status.value = s.data; backups.value = b.data
  } catch (e) { loadError.value = errMsg(e) } finally { loading.value = false }
}
onMounted(load)

async function backupNow() {
  if (busy.value) return
  busy.value = true
  try { const { data } = await api.post('/system/backups/', {}); toast.success(`Backup taken: ${data?.name || 'done'}`); await load() }
  catch (e) { toast.error(errMsg(e, 'The backup failed.')) } finally { busy.value = false }
}

async function download(name: string) {
  if (downloading.value) return
  downloading.value = name
  try {
    const res = await api.get(`/system/backups/${name}/download/`, { responseType: 'blob' })
    const blob = res.data instanceof Blob ? res.data : new Blob([res.data], { type: 'application/zip' })
    const href = URL.createObjectURL(blob)
    const a = document.createElement('a'); a.href = href; a.download = `${name}.zip`
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(href), 2000)
  } catch (e) { toast.error(errMsg(e, 'Could not download the backup.')) } finally { downloading.value = '' }
}

const size = (b?: number | null) => {
  if (b == null) return '—'
  if (b >= 1024 ** 3) return `${(b / 1024 ** 3).toFixed(1)} GB`
  if (b >= 1024 ** 2) return `${(b / 1024 ** 2).toFixed(1)} MB`
  return `${Math.max(1, Math.round(b / 1024))} KB`
}
const ageText = computed(() => {
  const h = status.value?.backups?.latest_age_hours
  if (h == null) return 'Never'
  if (h < 1) return 'Less than an hour ago'
  if (h < 48) return `${Math.round(h)} hour(s) ago`
  return `${Math.floor(h / 24)} days ago`
})
const backupTone = computed(() => {
  const h = status.value?.backups?.latest_age_hours
  return h == null ? 'bad' : h > (status.value?.backups?.stale_after_hours || 48) ? 'warn' : 'good'
})
const icon: Record<string, string> = { danger: 'fa-circle-exclamation', warn: 'fa-triangle-exclamation', info: 'fa-circle-info' }
</script>

<template>
  <div>
    <div class="head">
      <div><h3 class="ui-h2">Backups & system health</h3><p class="ui-hint">Checks the server, the database and the last backup. Take a backup before any big change.</p></div>
      <div class="btns">
        <button class="ui-btn ui-btn-ghost" :disabled="loading" @click="load"><i class="fa-solid fa-rotate"></i> Check again</button>
        <button class="ui-btn ui-btn-primary" :disabled="busy" @click="backupNow"><span v-if="busy" class="ui-spin"></span><template v-else><i class="fa-solid fa-box-archive"></i> Back up now</template></button>
      </div>
    </div>

    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <div v-else-if="loading && !status" class="muted"><i class="fa-solid fa-circle-notch fa-spin"></i> Checking…</div>
    <template v-else-if="status">
      <div class="tiles">
        <div class="tile" :class="status.database.ok ? 'good' : 'bad'"><small>Database</small><b>{{ status.database.ok ? 'Working' : 'Not reachable' }}</b><span>{{ status.database.engine }}</span></div>
        <div class="tile" :class="backupTone"><small>Last backup</small><b>{{ ageText }}</b><span>{{ status.backups.count }} kept</span></div>
        <div class="tile" :class="status.disk && status.disk.free_pct < 10 ? 'bad' : 'good'"><small>Disk space free</small><b>{{ status.disk ? size(status.disk.free_bytes) : '—' }}</b><span v-if="status.disk">{{ status.disk.free_pct }}% of {{ size(status.disk.total_bytes) }}</span></div>
        <div class="tile" :class="status.jobs.failed_24h || status.jobs.stuck ? 'warn' : 'good'"><small>Background jobs</small><b>{{ status.jobs.queued }} waiting</b><span>{{ status.jobs.failed_24h }} failed today</span></div>
      </div>

      <ul v-if="status.warnings.length" class="warns">
        <li v-for="(w, i) in status.warnings" :key="i" :class="w.level"><i class="fa-solid" :class="icon[w.level]"></i>{{ w.text }}</li>
      </ul>
      <p v-else class="allgood"><i class="fa-solid fa-circle-check"></i> Everything looks healthy.</p>

      <h3 class="ui-h2 mt">Backups</h3>
      <p class="ui-hint mb">Kept in the <code>backups</code> folder on the server. Copy them to a USB drive or cloud folder regularly. To restore, use NISDAS.bat on the server.<template v-if="!auth.isSuperAdmin"> Only the Super Administrator can download a backup.</template></p>
      <table v-if="backups.length" class="t">
        <thead><tr><th>Taken</th><th>Records</th><th>Files</th><th>Size</th><th></th></tr></thead>
        <tbody>
          <tr v-for="b in backups" :key="b.name">
            <td><b>{{ fmtDateTime(b.taken_at) }}</b><small class="nm">{{ b.name }}</small><span v-if="!b.complete" class="ui-badge bad">Incomplete</span></td>
            <td>{{ b.records != null ? b.records.toLocaleString() : '—' }}</td>
            <td>{{ b.media_files ?? '—' }}</td>
            <td>{{ size(b.size_bytes) }}</td>
            <td class="r"><button v-if="auth.isSuperAdmin" class="ui-btn ui-btn-ghost xs" :disabled="!!downloading" @click="download(b.name)"><span v-if="downloading === b.name" class="ui-spin"></span><template v-else><i class="fa-solid fa-download"></i> Download</template></button></td>
          </tr>
        </tbody>
      </table>
      <p v-else class="muted">No backups yet.</p>
      <p class="ui-hint mt">Server: Python {{ status.versions.python }}, Django {{ status.versions.django }}. Uptime monitors can check <code>/api/v1/health/</code>.</p>
    </template>
  </div>
</template>

<style scoped>
.head { display:flex; justify-content:space-between; gap:14px; flex-wrap:wrap; align-items:flex-start; margin-bottom:16px; }
.btns { display:flex; gap:8px; flex-wrap:wrap; }
.muted { color:var(--nis-muted); font-size:13.5px; padding:12px 0; }
.tiles { display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:12px; }
.tile { border:1px solid var(--nis-line); border-left:4px solid var(--tone); border-radius:12px; padding:12px 14px; display:flex; flex-direction:column; gap:2px; --tone:#16a34a; }
.tile.warn { --tone:#d97706; } .tile.bad { --tone:#dc2626; }
.tile small { font-size:11.5px; text-transform:uppercase; letter-spacing:.5px; color:var(--nis-muted); font-weight:700; }
.tile b { font-size:16px; color:var(--nis-ink); } .tile span { font-size:12px; color:var(--nis-muted); }
.warns { list-style:none; padding:0; margin:16px 0 0; display:flex; flex-direction:column; gap:8px; }
.warns li { display:flex; gap:10px; align-items:flex-start; padding:10px 12px; border-radius:10px; font-size:13.5px; background:#eff6ff; color:#1e3a8a; }
.warns li i { margin-top:2px; } .warns li.warn { background:#fffbeb; color:#92400e; } .warns li.danger { background:#fef2f2; color:#991b1b; }
.allgood { margin-top:16px; color:#15803d; font-weight:600; font-size:13.5px; } .allgood i { margin-right:6px; }
.t { width:100%; border-collapse:collapse; font-size:13.5px; } .t th { text-align:left; font-size:11.5px; text-transform:uppercase; letter-spacing:.5px; color:var(--nis-muted); padding:8px; border-bottom:1px solid var(--nis-line); }
.t td { padding:8px; border-bottom:1px solid var(--nis-line); vertical-align:middle; } .t td.r { text-align:right; }
.nm { display:block; font-size:11.5px; color:var(--nis-muted); }
.ui-badge.bad { margin-left:6px; background:#fef2f2; color:#b91c1c; font-size:11px; padding:2px 6px; border-radius:6px; }
.mt { margin-top:22px; } .mb { margin-bottom:10px; }
code { font-size:12px; background:var(--nis-surface-2); padding:1px 5px; border-radius:5px; }
</style>
