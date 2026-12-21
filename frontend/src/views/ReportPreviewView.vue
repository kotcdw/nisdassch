<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '@/lib/api'
import { today } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import ExportMenu from '@/components/app/ExportMenu.vue'
import { findReport } from '@/lib/reports'

const route = useRoute()
const router = useRouter()
const toast = useToast()

const kind = computed(() => String(route.params.kind || ''))
const report = computed(() => findReport(kind.value))

const pdfUrl = ref<string | null>(null)
const loading = ref(false)
const dateFrom = ref(String(route.query.from || ''))
const dateTo = ref(String(route.query.to || ''))
const busyFormat = ref('')

function revoke() { if (pdfUrl.value) { URL.revokeObjectURL(pdfUrl.value); pdfUrl.value = null } }

async function loadPdf() {
  if (!report.value) return
  loading.value = true
  const params: Record<string, string> = { file: 'pdf' }
  if (dateFrom.value) params.date_from = dateFrom.value
  if (dateTo.value) params.date_to = dateTo.value
  try {
    const res = await api.get(`/exports/${kind.value}/`, { params, responseType: 'blob' })
    const blob = res.data instanceof Blob ? res.data : new Blob([res.data], { type: 'application/pdf' })
    revoke()
    pdfUrl.value = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }))
  } catch (e: any) {
    const status = e?.response?.status
    toast.error(status === 403 ? 'Your role does not have access to this report.' : errMsg(e, 'Could not load the report.'))
  } finally { loading.value = false }
}

async function saveAs(file: string) {
  if (!report.value || busyFormat.value) return
  busyFormat.value = file
  const params: Record<string, string> = { file }
  if (dateFrom.value) params.date_from = dateFrom.value
  if (dateTo.value) params.date_to = dateTo.value
  try {
    const res = await api.get(`/exports/${kind.value}/`, { params, responseType: 'blob' })
    const blob = res.data instanceof Blob ? res.data : new Blob([res.data])
    const cd = String(res.headers?.['content-disposition'] || '')
    const match = cd.match(/filename="?([^";]+)"?/i)
    const filename = match?.[1] || `nisdas-${kind.value}-${today()}.${file}`
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove()
    URL.revokeObjectURL(url)
    toast.success(`${filename} downloaded.`)
  } catch (e: any) {
    const status = e?.response?.status
    toast.error(status === 403 ? 'Your role does not have access to this export.' : errMsg(e, 'Could not prepare the export.'))
  } finally { busyFormat.value = '' }
}

function back() { router.push({ name: 'reports' }) }
function openInNewTab() { if (pdfUrl.value) window.open(pdfUrl.value, '_blank') }
function applyDates() { loadPdf() }

onMounted(() => { if (!report.value) { router.replace({ name: 'reports' }); return } loadPdf() })
watch(() => route.params.kind, (k) => { if (k) loadPdf() })
onBeforeUnmount(revoke)
</script>

<template>
  <div class="rv-page">
    <header class="rv-bar">
      <button type="button" class="rv-back" title="Back to reports" @click="back">
        <i class="fa-solid fa-arrow-left"></i>
      </button>
      <div class="rv-heading">
        <small>{{ report?.meta || 'Report' }}</small>
        <h1>{{ report?.title || 'Preview' }}</h1>
      </div>

      <div class="rv-dates" v-if="report?.dates !== false">
        <label><input type="date" v-model="dateFrom" @change="applyDates" /></label>
        <span class="rv-dash">–</span>
        <label><input type="date" v-model="dateTo" @change="applyDates" /></label>
      </div>
      <span class="grow"></span>
      <button type="button" class="rv-icon" :title="'Open in new tab'" @click="openInNewTab" :disabled="!pdfUrl">
        <i class="fa-solid fa-arrow-up-right-from-square"></i>
      </button>
      <ExportMenu look="btn" small label="Save as"
        :formats="['xlsx', 'docx', 'csv', 'pdf']"
        :disabled="busyFormat !== ''"
        @pick="saveAs" />
    </header>

    <div class="rv-frame">
      <div v-if="loading" class="rv-load"><span class="ui-spin"></span> Loading preview…</div>
      <iframe v-else-if="pdfUrl" :src="pdfUrl" class="rv-iframe" :title="report?.title || 'Report preview'"></iframe>
      <div v-else class="rv-empty">
        <i class="fa-regular fa-file-pdf"></i>
        <p>Preview could not be loaded.</p>
        <button type="button" class="ui-btn ui-btn-ghost" @click="loadPdf">Try again</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rv-page { display: flex; flex-direction: column; height: calc(100vh - 80px); min-height: 520px; }
.rv-bar { display: flex; align-items: center; gap: 12px; padding: 10px 14px; background: #fff; border: 1px solid var(--nis-line); border-radius: 14px; margin-bottom: 10px; }
.rv-back { width: 34px; height: 34px; border-radius: 9px; border: 1.5px solid var(--nis-line-2); background: #fff; color: var(--nis-navy); display: grid; place-items: center; cursor: pointer; font-size: 13px; }
.rv-back:hover { border-color: var(--nis-royal); color: var(--nis-royal); }
.rv-heading { line-height: 1.1; min-width: 0; }
.rv-heading small { font-size: 10px; font-weight: 800; letter-spacing: .6px; text-transform: uppercase; color: var(--nis-muted); display: block; }
.rv-heading h1 { font-size: 16px; font-weight: 800; color: var(--nis-navy); margin: 2px 0 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rv-dates { display: inline-flex; align-items: center; gap: 6px; }
.rv-dates input[type=date] { height: 30px; padding: 0 8px; border: 1px solid var(--nis-line-2); border-radius: 8px; font: inherit; font-size: 12px; color: var(--nis-ink-2); background: #fff; }
.rv-dash { color: var(--nis-muted); font-weight: 700; }
.grow { flex: 1; }
.rv-icon { width: 34px; height: 34px; border-radius: 9px; border: 1.5px solid var(--nis-line-2); background: #fff; color: var(--nis-navy); display: grid; place-items: center; cursor: pointer; font-size: 13px; }
.rv-icon:hover:not(:disabled) { border-color: var(--nis-royal); color: var(--nis-royal); }
.rv-icon:disabled { opacity: .5; cursor: not-allowed; }
.rv-frame { flex: 1; background: #475569; border-radius: 14px; overflow: hidden; display: flex; align-items: stretch; justify-content: stretch; min-height: 0; }
.rv-iframe { flex: 1; width: 100%; height: 100%; border: 0; background: #e2e8f0; }
.rv-load, .rv-empty { flex: 1; display: grid; place-items: center; color: #e2e8f0; font-size: 14px; gap: 10px; }
.rv-empty i { font-size: 36px; color: #94a3b8; }
.rv-empty p { margin: 0; }
</style>
