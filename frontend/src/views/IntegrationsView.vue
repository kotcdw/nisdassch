<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '@/lib/api'
import { rows, fmtDateTime } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import DataTable from '@/components/app/DataTable.vue'
import SidePanel from '@/components/app/SidePanel.vue'

const toast = useToast()
const integrations = ref<any[]>([])
const submissions = ref<any[]>([])
const imports = ref<any[]>([])
const loading = ref(true)
const loadError = ref('')

const icons: Record<string, string> = { ges: 'fa-school', waec: 'fa-id-card', gra: 'fa-coins', ssnit: 'fa-shield-heart', bank: 'fa-building-columns' }
const statusTone: Record<string, string> = { connected: 'ui-badge-green', sandbox: 'ui-badge-navy', not_configured: 'ui-badge-grey', error: 'ui-badge-amber' }
const statusLabel: Record<string, string> = { connected: 'Connected', sandbox: 'Sandbox mode', not_configured: 'Not configured', error: 'Connection error' }

async function load() {
  loading.value = true; loadError.value = ''
  try {
    const [i, s, b] = await Promise.all([
      api.get('/integrations/'), api.get('/integrations/submissions/'), api.get('/integrations/bank/import/'),
    ])
    integrations.value = rows(i.data); submissions.value = rows(s.data); imports.value = rows(b.data)
  } catch (e: any) {
    loadError.value = e?.response?.status === 403 ? 'External integrations are only available to school administrators.' : errMsg(e, 'Could not load integrations.')
  } finally { loading.value = false }
}
onMounted(load)

const panel = ref(false); const editing = ref<any>(null); const saving = ref(false)
const form = reactive({ base_url: '', api_key: '', client_id: '', client_secret: '', mode: 'sandbox', enabled: false })
function configure(i: any) {
  editing.value = i
  Object.assign(form, { base_url: i.base_url || '', api_key: '', client_id: i.client_id || '', client_secret: '', mode: i.mode || 'sandbox', enabled: !!i.enabled })
  panel.value = true
}
async function saveConfig() {
  if (!editing.value) return
  saving.value = true
  try {
    const payload: any = { base_url: form.base_url.trim(), client_id: form.client_id.trim(), mode: form.mode, enabled: form.enabled }
    if (form.api_key.trim()) payload.api_key = form.api_key.trim()
    if (form.client_secret.trim()) payload.client_secret = form.client_secret.trim()
    await api.patch(`/integrations/${editing.value.id}/`, payload)
    toast.success(`${editing.value.name} updated.`); panel.value = false; await load()
  } catch (e) { toast.error(errMsg(e, 'Could not save the integration.')) } finally { saving.value = false }
}

const testing = ref(0)
async function testConnection(i: any) {
  testing.value = i.id
  try {
    const { data } = await api.post(`/integrations/${i.id}/test/`)
    if (data.sandbox) toast.success(`${i.name}: sandbox ready.`)
    else if (data.ok) toast.success(`${i.name}: ${data.message}`)
    else toast.error(`${i.name}: ${data.message}`)
    await load()
  } catch (e) { toast.error(errMsg(e, 'Connection test failed.')) } finally { testing.value = 0 }
}

const previewOpen = ref(false); const preview = ref<any>(null); const previewing = ref(0)
const previewParams = reactive({ period: '', class_name: 'JHS 3' })
async function openPreview(i: any) {
  previewing.value = i.id; preview.value = null; previewOpen.value = true
  try {
    const params: any = {}
    if (previewParams.period) params.period = previewParams.period
    if (previewParams.class_name) params.class_name = previewParams.class_name
    const { data } = await api.get(`/integrations/${i.id}/preview/`, { params })
    preview.value = { ...data, integration: i }
  } catch (e) { toast.error(errMsg(e, 'Could not build the payload.')); previewOpen.value = false } finally { previewing.value = 0 }
}

const submitting = ref(0)
async function submitIntegration(i: any) {
  if (submitting.value) return
  submitting.value = i.id
  try {
    const payload: any = {}
    if (i.key === 'gra' || i.key === 'ssnit') payload.period = previewParams.period || undefined
    if (i.key === 'waec') payload.class_name = previewParams.class_name || undefined
    const { data } = await api.post(`/integrations/${i.id}/submit/`, payload)
    const label = data.status === 'simulated' ? 'recorded in sandbox mode' : data.status === 'sent' ? 'submitted successfully' : 'submission failed'
    if (data.status === 'failed') toast.error(`${i.name} ${label}: ${data.error || 'provider error'}`)
    else toast.success(`${i.name} ${label} · ${data.reference}`)
    await load()
  } catch (e) { toast.error(errMsg(e, 'Could not submit.')) } finally { submitting.value = 0 }
}

const bank = computed(() => integrations.value.find(i => i.key === 'bank'))
const bankName = ref(''); const bankFile = ref<File | null>(null); const importing = ref(false)
function onStatement(e: Event) { bankFile.value = (e.target as HTMLInputElement).files?.[0] || null }
async function importStatement() {
  if (!bankFile.value || importing.value) return
  importing.value = true
  try {
    const fd = new FormData()
    fd.append('bank_name', bankName.value.trim() || 'Bank')
    fd.append('file', bankFile.value)
    const { data } = await api.post('/integrations/bank/import/', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
    toast.success(`Imported ${data.rows_total} rows · ${data.rows_matched} matched`)
    bankFile.value = null; await load()
  } catch (e) { toast.error(errMsg(e, 'Could not import the bank statement.')) } finally { importing.value = false }
}

const subCols = [
  { key: 'reference', label: 'Reference', width: '150px' }, { key: 'integration_name', label: 'Integration', width: '170px' },
  { key: 'status', label: 'Status', width: '120px' }, { key: 'created_at', label: 'Created', width: '160px' },
  { key: 'error', label: 'Response' },
]
const subRows = computed(() => submissions.value.map(s => ({
  ...s,
  integration_name: integrations.value.find(i => i.id === s.integration)?.name || `#${s.integration}`,
})))
</script>

<template>
  <div>
    <PageHeader eyebrow="Administration" title="Integrations" subtitle="Submit statutory returns and connect external school services">
      <button class="ui-btn ui-btn-ghost" :disabled="loading" @click="load"><i class="fa-solid fa-rotate" :class="{ 'fa-spin': loading }"></i> Refresh</button>
    </PageHeader>
    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else>
      <div class="int-grid">
        <article v-for="i in integrations" :key="i.id" class="ui-card int-card">
          <header class="int-head">
            <span class="int-icon"><i class="fa-solid" :class="icons[i.key] || 'fa-plug'"></i></span>
            <span class="ui-badge" :class="statusTone[i.status]">{{ statusLabel[i.status] || i.status }}</span>
          </header>
          <h2>{{ i.name }}</h2>
          <p>{{ i.description }}</p>
          <div class="int-meta">
            <span><i class="fa-solid fa-link"></i> {{ i.base_url || 'No endpoint configured' }}</span>
            <span v-if="i.last_test_message"><i class="fa-solid fa-vial"></i> {{ i.last_test_message }}</span>
          </div>
          <div class="int-actions">
            <button class="ui-btn ui-btn-ghost sm" @click="configure(i)"><i class="fa-solid fa-gear"></i> Configure</button>
            <button class="ui-btn ui-btn-ghost sm" :disabled="testing === i.id" @click="testConnection(i)"><i class="fa-solid fa-plug-circle-check"></i> {{ testing === i.id ? 'Testing…' : 'Test' }}</button>
            <button class="ui-btn ui-btn-ghost sm" @click="openPreview(i)"><i class="fa-solid fa-eye"></i> Preview</button>
            <button class="ui-btn ui-btn-primary sm" :disabled="submitting === i.id" @click="submitIntegration(i)">
              <i class="fa-solid fa-paper-plane"></i> {{ submitting === i.id ? 'Submitting…' : 'Submit' }}
            </button>
          </div>
        </article>
      </div>

      <section v-if="bank" class="ui-card bank-panel">
        <header class="bank-head">
          <div>
            <span class="ui-eyebrow">Bank reconciliation</span>
            <h2 class="ui-h2">Import a bank statement</h2>
            <p class="ui-hint">CSV columns: date, reference, narration, amount. Rows are matched to invoices or payments by reference and amount.</p>
          </div>
          <div class="bank-form">
            <input class="ui-input" v-model="bankName" placeholder="Bank name" />
            <input class="ui-input file" type="file" accept=".csv,text/csv" @change="onStatement" />
            <button class="ui-btn ui-btn-primary sm" :disabled="!bankFile || importing" @click="importStatement"><i class="fa-solid fa-file-import"></i> {{ importing ? 'Importing…' : 'Import statement' }}</button>
          </div>
        </header>
        <div v-if="imports.length" class="imports">
          <div v-for="imp in imports.slice(0, 6)" :key="imp.id" class="import-row">
            <b>{{ imp.bank_name }}</b>
            <span>{{ imp.filename }}</span>
            <span class="ui-badge ui-badge-green">{{ imp.rows_matched }} matched</span>
            <span class="ui-badge" :class="imp.rows_unmatched ? 'ui-badge-amber' : 'ui-badge-grey'">{{ imp.rows_unmatched }} unmatched</span>
            <time>{{ fmtDateTime(imp.created_at) }}</time>
          </div>
        </div>
        <p v-else class="ui-hint">No bank statements imported yet.</p>
      </section>

      <section class="sub-section">
        <h2 class="ui-h2">Submission history</h2>
        <DataTable :cols="subCols" :rows="subRows" :loading="loading" empty="No external submissions yet.">
          <template #status="{ row }"><span class="ui-badge" :class="row.status === 'sent' ? 'ui-badge-green' : row.status === 'failed' ? 'ui-badge-red' : row.status === 'simulated' ? 'ui-badge-navy' : 'ui-badge-grey'">{{ row.status }}</span></template>
          <template #created_at="{ value }">{{ fmtDateTime(value) }}</template>
          <template #error="{ row }">{{ row.error || row.response?.mode || '—' }}</template>
        </DataTable>
      </section>
    </template>

    <SidePanel :open="panel" :title="editing ? `Configure ${editing.name}` : 'Configure integration'" subtitle="Credentials are stored server-side" @close="panel = false">
      <div class="cfg">
        <div class="ui-field"><label class="ui-label">Endpoint URL</label><input class="ui-input" v-model="form.base_url" placeholder="https://api.example.gov.gh/…" /></div>
        <div class="ui-field"><label class="ui-label">API key {{ editing?.api_key_set ? '(already set — leave blank to keep)' : '' }}</label><input class="ui-input" type="password" v-model="form.api_key" placeholder="API key or bearer token" /></div>
        <div class="ui-field"><label class="ui-label">Client ID</label><input class="ui-input" v-model="form.client_id" /></div>
        <div class="ui-field"><label class="ui-label">Client secret {{ editing?.client_secret_set ? '(already set — leave blank to keep)' : '' }}</label><input class="ui-input" type="password" v-model="form.client_secret" /></div>
        <div class="ui-field"><label class="ui-label">Mode</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.mode"><option value="sandbox">Sandbox</option><option value="live">Live</option></select></div></div>
        <label class="ui-check"><input type="checkbox" v-model="form.enabled" /><span class="box"><i class="fa-solid fa-check"></i></span><span class="txt">Enabled</span></label>
        <p class="ui-hint">Submissions only reach the live endpoint when enabled, mode is live, and both URL and API key are set. Otherwise they are recorded in sandbox mode.</p>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" @click="panel = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" :disabled="saving" @click="saveConfig"><span v-if="saving" class="ui-spin"></span><template v-else>Save configuration</template></button>
      </template>
    </SidePanel>

    <SidePanel :open="previewOpen" :title="preview?.integration?.name ? `${preview.integration.name} preview` : 'Payload preview'" :subtitle="preview?.reference || ''" wide @close="previewOpen = false">
      <div v-if="previewing" class="ui-hint">Building payload…</div>
      <div v-else-if="preview">
        <div class="preview-params">
          <div class="ui-field"><label class="ui-label">Period (YYYY-MM)</label><input class="ui-input" v-model="previewParams.period" placeholder="2026-10" /></div>
          <div class="ui-field"><label class="ui-label">Class (WAEC)</label><input class="ui-input" v-model="previewParams.class_name" placeholder="JHS 3" /></div>
        </div>
        <pre class="json">{{ JSON.stringify(preview.payload, null, 2) }}</pre>
      </div>
    </SidePanel>
  </div>
</template>

<style scoped>
.int-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; margin-bottom: 18px; }
.int-card { padding: 18px; display: flex; flex-direction: column; gap: 8px; }
.int-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.int-icon { width: 40px; height: 40px; border-radius: 11px; background: var(--nis-brand-soft); color: var(--nis-brand); display: grid; place-items: center; font-size: 16px; }
.int-card h2 { font-size: 16px; font-weight: 800; color: var(--nis-navy); }
.int-card p { font-size: 12.5px; color: var(--nis-muted); line-height: 1.45; flex: 1; }
.int-meta { font-size: 11.5px; color: var(--nis-muted); display: flex; flex-direction: column; gap: 3px; }
.int-meta i { width: 14px; font-size: 10px; }
.int-actions { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px; }
.int-actions .sm, .bank-form .sm { height: 34px; padding: 0 10px; font-size: 12px; }
.bank-panel { padding: 18px 20px; margin-bottom: 20px; }
.bank-head { display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: flex-start; margin-bottom: 12px; }
.bank-form { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.bank-form .ui-input { height: 38px; font-size: 12.5px; width: 180px; }
.bank-form .file { padding: 6px; width: 220px; }
.imports { display: flex; flex-direction: column; gap: 6px; }
.import-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 12.5px; padding: 8px 10px; border: 1px solid var(--nis-line); border-radius: 10px; background: var(--nis-surface-2); }
.import-row b { color: var(--nis-navy); } .import-row time { margin-left: auto; color: var(--nis-muted); font-size: 11px; }
.sub-section h2 { margin-bottom: 10px; }
.cfg { display: flex; flex-direction: column; gap: 14px; }
.preview-params { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 12px; }
.json { background: var(--nis-surface-2); border: 1px solid var(--nis-line); border-radius: 12px; padding: 12px; font-family: var(--nis-font-mono); font-size: 11.5px; line-height: 1.5; max-height: 460px; overflow: auto; color: var(--nis-ink-2); }
</style>
