<script setup lang="ts">
import { ref, computed } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { api } from '@/lib/api'
import { today } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import ExportMenu from '@/components/app/ExportMenu.vue'
import ReportThumb from '@/components/reports/ReportThumb.vue'
import { reportsByGroup } from '@/lib/reports'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const toast = useToast()
const auth = useAuthStore()
const busy = ref('')
const dateFrom = ref('')
const dateTo = ref('')
const query = ref('')

const sections = computed(() => {
  const q = query.value.trim().toLowerCase()
  const all = reportsByGroup()
    .map(s => ({ ...s, items: s.items.filter(r => auth.canReport(r.kind)) }))
    .filter(s => s.items.length > 0)
  if (!q) return all
  return all
    .map(s => ({ ...s, items: s.items.filter(r => r.title.toLowerCase().includes(q) || r.meta.toLowerCase().includes(q)) }))
    .filter(s => s.items.length > 0)
})

const nothingVisible = computed(() => sections.value.length === 0)

function openPreview(kind: string) {
  router.push({
    name: 'report_preview',
    params: { kind },
    query: {
      ...(dateFrom.value ? { from: dateFrom.value } : {}),
      ...(dateTo.value ? { to: dateTo.value } : {}),
    },
  })
}

async function download(kind: string, file: string = 'xlsx') {
  if (busy.value) return
  busy.value = kind
  const params: Record<string, string> = { file }
  if (dateFrom.value) params.date_from = dateFrom.value
  if (dateTo.value) params.date_to = dateTo.value
  try {
    const res = await api.get(`/exports/${kind}/`, { params, responseType: 'blob' })
    const blob = res.data instanceof Blob ? res.data : new Blob([res.data], { type: 'text/csv' })
    const cd = String(res.headers?.['content-disposition'] || '')
    const match = cd.match(/filename="?([^";]+)"?/i)
    const filename = match?.[1] || `nisdas-${kind}-${today()}.${file}`
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove()
    URL.revokeObjectURL(url)
    toast.success(`${filename} downloaded.`)
  } catch (e: any) {
    const status = e?.response?.status
    toast.error(status === 403 ? 'Your role does not have access to this export.' : status === 401 ? 'Please sign in again to export.' : errMsg(e, 'Could not prepare the export.'))
  } finally { busy.value = '' }
}
</script>

<template>
  <div class="rp-page">
    <header class="rp-top">
      <h1 class="rp-h1">Reports</h1>
      <span class="grow"></span>
      <label class="rp-search">
        <i class="fa-solid fa-magnifying-glass"></i>
        <input type="text" v-model="query" placeholder="Search reports" />
      </label>
      <label class="rp-date"><input type="date" v-model="dateFrom" /></label>
      <span class="rp-dash">–</span>
      <label class="rp-date"><input type="date" v-model="dateTo" /></label>
    </header>

    <section v-if="nothingVisible" class="rp-empty">
      <i class="fa-regular fa-folder-open"></i>
      <p>Your role has not been given access to any reports.</p>
      <small>Ask the Super Administrator to grant you report access on the <b>Role access</b> screen.
        <RouterLink to="/help#reports" class="help-link">Read the Reports guide →</RouterLink>
      </small>
    </section>

    <section v-for="s in sections" :key="s.group" class="rp-section">
      <h2 class="rp-section-title">{{ s.label }}</h2>
      <div class="thumb-grid">
        <article v-for="x in s.items" :key="x.kind" class="thumb-card" :class="{ loading: busy === x.kind }"
          @click="openPreview(x.kind)">
          <div class="thumb-art">
            <ReportThumb :kind="x.kind" :tone="x.tone" :title="x.title" />
            <div v-if="busy === x.kind" class="thumb-busy"><span class="ui-spin"></span></div>
          </div>
          <div class="thumb-foot">
            <span class="thumb-name">{{ x.title }}</span>
            <span class="thumb-menu" @click.stop>
              <ExportMenu look="pill" small label=""
                :formats="['xlsx', 'docx', 'csv', 'pdf']"
                :disabled="!!busy && busy !== x.kind"
                @pick="f => download(x.kind, f)" />
            </span>
          </div>
        </article>
      </div>
    </section>

    <div v-if="!sections.length" class="rp-empty">
      <i class="fa-regular fa-folder-open"></i>
      <p>No reports match “{{ query }}”.</p>
    </div>
  </div>
</template>

<style scoped>
.rp-page { display: flex; flex-direction: column; }

.rp-top { display: flex; align-items: center; gap: 10px; margin-bottom: 18px; padding: 0 2px; }
.rp-h1 { font-size: 22px; font-weight: 800; color: var(--nis-navy); margin: 0; letter-spacing: -0.3px; }
.grow { flex: 1; }
.rp-search { position: relative; display: inline-flex; align-items: center; }
.rp-search i { position: absolute; left: 10px; color: var(--nis-muted); font-size: 11px; }
.rp-search input { height: 30px; padding: 0 10px 0 28px; border: 1px solid var(--nis-line-2); border-radius: 8px; font: inherit; font-size: 12.5px; background: #fff; width: 180px; }
.rp-search input:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }
.rp-date input[type="date"] { height: 30px; padding: 0 8px; border: 1px solid var(--nis-line-2); border-radius: 8px; font: inherit; font-size: 12px; color: var(--nis-ink-2); background: #fff; }
.rp-dash { color: var(--nis-muted); font-weight: 700; }

.rp-section { margin-bottom: 26px; }
.rp-section-title { font-size: 11.5px; font-weight: 800; letter-spacing: 1.2px; text-transform: uppercase; color: var(--nis-muted); margin: 0 0 12px; padding: 0 2px; border-bottom: 1px solid var(--nis-line); padding-bottom: 8px; }

.thumb-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 20px 16px; }
.thumb-card { cursor: pointer; display: flex; flex-direction: column; gap: 8px; background: transparent; border: 0; padding: 0; outline: 0; max-width: 180px; }
.thumb-art { position: relative; aspect-ratio: 140 / 196; border-radius: 8px; overflow: hidden; background: #fff; box-shadow: 0 2px 6px rgba(15,23,42,.08), 0 0 0 1px rgba(15,23,42,.05); transition: box-shadow .18s, transform .18s; }
.thumb-card:hover .thumb-art { transform: translateY(-3px); box-shadow: 0 12px 24px rgba(15,23,42,.14), 0 0 0 1px rgba(15,23,42,.06); }
.thumb-busy { position: absolute; inset: 0; background: rgba(255,255,255,.75); display: grid; place-items: center; }
.thumb-foot { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 0 2px; }
.thumb-name { font-size: 12px; font-weight: 700; color: var(--nis-navy); line-height: 1.25; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.thumb-menu { opacity: 0; transition: opacity .15s; }
.thumb-card:hover .thumb-menu, .thumb-menu:focus-within { opacity: 1; }
.thumb-menu :deep(.exp-btn) { height: 24px; min-width: 24px; padding: 0 6px; font-size: 10.5px; border-radius: 6px; }
.thumb-menu :deep(.exp-btn) .caret { margin-left: 0; }

.rp-empty { padding: 40px 20px; text-align: center; color: var(--nis-muted); }
.rp-empty i { font-size: 32px; color: var(--nis-line-2); }
.rp-empty p { margin: 8px 0 0; font-size: 13px; }

.rp-empty { text-align: center; padding: 60px 24px; color: var(--nis-muted); }
.rp-empty i { font-size: 36px; opacity: .4; margin-bottom: 10px; display: block; }
.rp-empty p { font-size: 14px; font-weight: 600; color: var(--nis-ink); margin: 0 0 4px; }
.rp-empty small { font-size: 12px; }

.rp-empty .help-link { display: inline-block; margin-top: 10px; color: var(--nis-royal); font-weight: 700; text-decoration: none; }
.rp-empty .help-link:hover { text-decoration: underline; }
</style>
