<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '@/lib/api'
import { useTabQuery } from '@/lib/tabQuery'
import { rows, fmtDateTime } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import DataTable from '@/components/app/DataTable.vue'
import SidePanel from '@/components/app/SidePanel.vue'

const toast = useToast(); const auth = useAuthStore()
const campaigns = ref<any[]>([]); const templates = ref<any[]>([]); const classes = ref<any[]>([]); const messages = ref<any[]>([])
const loading = ref(true); const loadError = ref('')
const tab = useTabQuery(['campaigns', 'templates', 'log', 'usage'] as const, 'campaigns')
const usage = ref<any>(null); const usageBusy = ref(false)
async function loadUsage() { usageBusy.value = true; try { usage.value = (await api.get('/messaging/usage/')).data } catch (e) { toast.error(errMsg(e)) } finally { usageBusy.value = false } }
const q = ref(''); const status = ref('')

async function load() {
  loading.value = true; loadError.value = ''
  try {
    const [c, t, k, m] = await Promise.all([
      api.get('/sms-campaigns/?page_size=200'), api.get('/sms-templates/'),
      api.get('/classes/?page_size=200'), api.get('/sms-messages/?page_size=300'),
    ])
    campaigns.value = rows(c.data); templates.value = rows(t.data); classes.value = rows(k.data); messages.value = rows(m.data)
  } catch (e: any) {
    loadError.value = e?.response?.status === 403 ? 'Messaging is only available to administrators and bursars.' : errMsg(e)
  } finally { loading.value = false }
}
onMounted(() => { load(); if (tab.value === 'usage') loadUsage() })
watch(tab, (t) => { q.value = ''; status.value = ''; if (t === 'usage') loadUsage() })

const tone: Record<string, string> = { sent: 'ui-badge-green', sending: 'ui-badge-amber', failed: 'ui-badge-red', draft: 'ui-badge-grey', delivered: 'ui-badge-green', queued: 'ui-badge-grey' }
const ccols = [
  { key: 'name', label: 'Campaign', sortable: true }, { key: 'scope_display', label: 'Audience', width: '160px' },
  { key: 'recipient_count', label: 'Recipients', width: '110px', align: 'center' as const },
  { key: 'sent_count', label: 'Sent / failed', width: '120px', align: 'center' as const },
  { key: 'created_at', label: 'Created', width: '150px', sortable: true }, { key: 'status', label: 'Status', width: '100px' },
]
const tcols = [
  { key: 'name', label: 'Template', width: '210px', sortable: true }, { key: 'description', label: 'Description', width: '210px' },
  { key: 'body', label: 'Message body' }, { key: 'is_active', label: 'Status', width: '100px' },
]
const mcols = [
  { key: 'recipient_name', label: 'Recipient', width: '180px' }, { key: 'phone', label: 'Phone', width: '130px' },
  { key: 'campaign_name', label: 'Campaign', width: '180px' }, { key: 'body', label: 'Message' },
  { key: 'status', label: 'Status', width: '110px' }, { key: 'created_at', label: 'Queued', width: '150px' },
]
const filteredCampaigns = computed(() => {
  const s = q.value.toLowerCase().trim()
  return campaigns.value.filter(c =>
    (!s || c.name?.toLowerCase().includes(s) || c.body?.toLowerCase().includes(s)) &&
    (!status.value || c.status === status.value))
})
const filteredTemplates = computed(() => {
  const s = q.value.toLowerCase().trim()
  return templates.value.filter(t => !s || t.name?.toLowerCase().includes(s) || t.body?.toLowerCase().includes(s) || t.description?.toLowerCase().includes(s))
})
const filteredMessages = computed(() => {
  const s = q.value.toLowerCase().trim()
  return messages.value.map(m => ({
    ...m,
    campaign_name: campaigns.value.find(c => c.id === m.campaign)?.name || '—',
  })).filter(m =>
    (!s || [m.recipient_name, m.phone, m.body, m.campaign_name].some(v => String(v || '').toLowerCase().includes(s))) &&
    (!status.value || m.status === status.value))
})
const placeholder = computed(() => tab.value === 'campaigns' ? 'Search campaigns…' : tab.value === 'templates' ? 'Search templates…' : 'Search recipient, phone or message…')
const shownCount = computed(() => tab.value === 'campaigns' ? filteredCampaigns.value.length : tab.value === 'templates' ? filteredTemplates.value.length : filteredMessages.value.length)

/* campaign composer */
const SCOPES = [{ v: 'all_parents', l: 'All parents' }, { v: 'one_class', l: 'One class' }, { v: 'overdue_fees', l: 'Parents with fees owing' }, { v: 'all_staff', l: 'All staff' }, { v: 'custom_phones', l: 'Specific numbers' }]
const panel = ref(false); const saving = ref(false); const sending = ref(false); const preview = ref<any>(null)
const form = reactive({ id: 0, name: '', scope: 'all_parents', scope_param: '', template: '', body: '' })
const segs = computed(() => Math.max(1, Math.ceil((form.body.length || 1) / 160)))
function openNew() { Object.assign(form, { id: 0, name: '', scope: 'all_parents', scope_param: '', template: '', body: '' }); preview.value = null; panel.value = true }
function openExisting(c: any) { Object.assign(form, { id: c.id, name: c.name, scope: c.scope, scope_param: c.scope_param || '', template: c.template || '', body: c.body }); preview.value = null; panel.value = true; if (c.status !== 'draft') loadPreview(c.id) }
function applyTemplate() { const t = templates.value.find(x => String(x.id) === String(form.template)); if (t) form.body = t.body }
async function saveDraft(silent = false) {
  if (!form.name.trim() || !form.body.trim()) { toast.error('Name and message are required.'); return null }
  saving.value = true
  try {
    const body = { name: form.name, scope: form.scope, scope_param: form.scope_param, template: form.template || null, body: form.body, status: 'draft', created_by: auth.user?.id }
    const { data } = form.id ? await api.patch(`/sms-campaigns/${form.id}/`, body) : await api.post('/sms-campaigns/', body)
    form.id = data.id; if (!silent) toast.success('Draft saved'); await load(); return data
  } catch (e) { toast.error(errMsg(e)); return null } finally { saving.value = false }
}
async function loadPreview(id: number) { try { preview.value = (await api.get(`/sms-campaigns/${id}/preview/`)).data } catch (e) { toast.error(errMsg(e)) } }
async function previewAudience() { const d = await saveDraft(true); if (d) await loadPreview(d.id) }
async function send() {
  const d = await saveDraft(true); if (!d) return
  if (!preview.value) await loadPreview(d.id)
  if (!confirm(`Send this SMS to ${preview.value?.count ?? '?'} recipient(s)? This cannot be undone.`)) return
  sending.value = true
  try {
    const { data } = await api.post(`/sms-campaigns/${d.id}/send/`)
    toast.success(`${data.sent} sent${data.failed ? `, ${data.failed} failed` : ''}${data.simulated ? ' (test mode)' : ''}`)
    panel.value = false; await load()
  } catch (e) { toast.error(errMsg(e)) } finally { sending.value = false }
}
const current = computed(() => campaigns.value.find(c => c.id === form.id))

/* template editor */
const tplOpen = ref(false); const tplSaving = ref(false); const tplEditing = ref(0)
const tplForm = reactive({ name: '', description: '', body: '', is_active: true })
function openNewTemplate() { tplEditing.value = 0; Object.assign(tplForm, { name: '', description: '', body: '', is_active: true }); tplOpen.value = true }
function openTemplate(t: any) { tplEditing.value = t.id; Object.assign(tplForm, { name: t.name, description: t.description || '', body: t.body, is_active: t.is_active }); tplOpen.value = true }
async function saveTemplate() {
  if (!tplForm.name.trim() || !tplForm.body.trim()) return toast.error('Template name and message body are required.')
  tplSaving.value = true
  try {
    if (tplEditing.value) await api.patch(`/sms-templates/${tplEditing.value}/`, tplForm)
    else await api.post('/sms-templates/', tplForm)
    toast.success(tplEditing.value ? 'Template updated' : 'Template created')
    tplOpen.value = false; await load()
  } catch (e) { toast.error(errMsg(e, 'Could not save the template.')) } finally { tplSaving.value = false }
}

/* delivery log detail */
const msgOpen = ref(false); const msg = ref<any>(null)
function openMessage(m: any) {
  msg.value = { ...m, campaign_name: campaigns.value.find(c => c.id === m.campaign)?.name || '—' }
  msgOpen.value = true
}
</script>

<template>
  <div>
    <PageHeader eyebrow="Messaging / SMS" :title="({ campaigns: 'Campaigns', templates: 'Templates', log: 'Delivery log', usage: 'SMS usage' } as const)[tab]"
      :subtitle="tab === 'campaigns' ? `${campaigns.length} campaign(s)` : tab === 'templates' ? `${templates.length} template(s)` : tab === 'log' ? `${messages.length} message(s)` : undefined">
      <button v-if="tab === 'templates'" class="ui-btn ui-btn-primary" @click="openNewTemplate"><i class="fa-solid fa-plus"></i> New template</button>
      <button v-else-if="tab === 'campaigns'" class="ui-btn ui-btn-primary" data-tour="sms.new" @click="openNew"><i class="fa-solid fa-paper-plane"></i> New message</button>
      <button class="ui-btn ui-btn-ghost" :disabled="loading" @click="load"><i class="fa-solid fa-rotate" :class="{ 'fa-spin': loading }"></i> Refresh</button>
    </PageHeader>


    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else>
      <section v-if="tab === 'usage'" class="usage">
        <div v-if="usageBusy && !usage" class="ui-hint">Loading…</div>
        <template v-else-if="usage">
          <p class="ui-hint">Sender ID <b>{{ usage.sender_id || 'not set' }}</b> via {{ usage.provider || 'your SMS provider' }}. One unit is up to 160 characters; longer messages use a unit for every 153 characters. Change the sender ID in <b>School settings → School profile</b>. Your remaining balance is shown in your SMS provider's dashboard.</p>
          <div class="u-cards">
            <div v-for="p in usage.periods" :key="p.key" class="ui-card u-card">
              <span>{{ p.label }}</span><b>{{ p.units }} <small>units</small></b>
              <small>{{ p.messages }} messages · {{ p.delivered + p.sent }} sent · <em :class="{ bad: p.failed }">{{ p.failed }} failed</em></small>
            </div>
          </div>
          <div class="u-split">
            <div class="ui-card u-box"><h3 class="ui-h2 sm">By month</h3>
              <table class="u-t"><thead><tr><th>Month</th><th class="r">Messages</th><th class="r">Units</th><th class="r">Failed</th></tr></thead>
                <tbody><tr v-for="m in usage.monthly" :key="m.month"><td>{{ m.month }}</td><td class="r">{{ m.messages }}</td><td class="r"><b>{{ m.units }}</b></td><td class="r">{{ m.failed }}</td></tr>
                  <tr v-if="!usage.monthly.length"><td colspan="4" class="ui-hint">No messages yet.</td></tr></tbody></table></div>
            <div class="ui-card u-box"><h3 class="ui-h2 sm">By campaign</h3>
              <table class="u-t"><tbody><tr v-for="c in usage.by_campaign" :key="c.campaign"><td>{{ c.campaign }}</td><td class="r"><b>{{ c.messages }}</b></td></tr>
                <tr v-if="!usage.by_campaign.length"><td class="ui-hint">No messages yet.</td></tr></tbody></table></div>
          </div>
          <div v-if="usage.recent_failed.length" class="ui-card u-box"><h3 class="ui-h2 sm">Recent failures</h3>
            <table class="u-t"><tbody><tr v-for="(f, i) in usage.recent_failed" :key="i"><td><b>{{ f.name || 'Recipient' }}</b> <span class="mono">{{ f.phone }}</span></td><td>{{ f.reason || '—' }}</td><td class="r">{{ fmtDateTime(f.at) }}</td></tr></tbody></table></div>
        </template>
      </section>
      <Toolbar v-else v-model="q" :placeholder="placeholder">
        <template v-if="tab === 'campaigns'">
          <button v-for="s in ['draft','sending','sent','failed']" :key="s" class="pill" :class="{ on: status === s }" @click="status = status === s ? '' : s">{{ s }}</button>
        </template>
        <select v-else-if="tab === 'log'" class="pill" v-model="status">
          <option value="">All statuses</option><option value="queued">Queued</option><option value="sent">Sent</option><option value="delivered">Delivered</option><option value="failed">Failed</option>
        </select>
        <span class="spacer"></span><span class="count">{{ shownCount }} shown</span>
      </Toolbar>

      <template v-if="tab === 'campaigns'">
        <DataTable :cols="ccols" :rows="filteredCampaigns" :loading="loading" clickable empty="No messages sent yet." @row="openExisting" data-tour="sms.table">
          <template #name="{ row }"><b>{{ row.name }}</b><div class="sub">{{ row.body?.slice(0, 80) }}</div></template>
          <template #sent_count="{ row }">{{ row.sent_count }} / <span class="fail">{{ row.failed_count }}</span></template>
          <template #created_at="{ value }">{{ fmtDateTime(value) }}</template>
          <template #status="{ row }"><span class="ui-badge" :class="tone[row.status]">{{ row.status_display || row.status }}</span></template>
        </DataTable>
      </template>

      <template v-else-if="tab === 'templates'">
        <DataTable :cols="tcols" :rows="filteredTemplates" :loading="loading" clickable empty="No SMS templates yet — create your first reusable message." @row="openTemplate">
          <template #name="{ row }"><b>{{ row.name }}</b></template>
          <template #description="{ value }">{{ value || '—' }}</template>
          <template #body="{ value }"><span class="body-preview">{{ value }}</span></template>
          <template #is_active="{ value }"><span class="ui-badge" :class="value ? 'ui-badge-green' : 'ui-badge-grey'">{{ value ? 'Active' : 'Inactive' }}</span></template>
        </DataTable>
      </template>

      <template v-else-if="tab === 'log'">
        <DataTable :cols="mcols" :rows="filteredMessages" :loading="loading" clickable empty="No SMS delivery records yet." @row="openMessage">
          <template #recipient_name="{ row }"><b>{{ row.recipient_name || 'Recipient' }}</b></template>
          <template #phone="{ value }"><span class="mono">{{ value }}</span></template>
          <template #body="{ value }"><span class="body-preview">{{ value }}</span></template>
          <template #status="{ row }"><span class="ui-badge" :class="tone[row.status] || 'ui-badge-grey'">{{ row.status_display || row.status }}</span></template>
          <template #created_at="{ value }">{{ fmtDateTime(value) }}</template>
        </DataTable>
      </template>
    </template>

    <!-- Campaign composer -->
    <SidePanel :open="panel" :title="form.id ? form.name : 'New message'" :subtitle="current?.status === 'sent' ? `Sent ${fmtDateTime(current.sent_at)} · ${current.sent_count} delivered to Hubtel` : 'Compose, preview the audience, then send'" wide @close="panel = false">
      <fieldset :disabled="current?.status === 'sent'" class="fs">
        <div class="formgrid">
          <div class="ui-field span2"><label class="ui-label">Campaign name <em>*</em></label><input class="ui-input" v-model="form.name" placeholder="e.g. Fees reminder – Term 1" /></div>
          <div class="ui-field"><label class="ui-label">Audience</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.scope" @change="preview = null"><option v-for="s in SCOPES" :key="s.v" :value="s.v">{{ s.l }}</option></select></div></div>
          <div class="ui-field" v-if="form.scope === 'one_class'"><label class="ui-label">Class</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.scope_param" @change="preview = null"><option value="">Select</option><option v-for="c in classes" :key="c.id" :value="String(c.id)">{{ c.name }}</option></select></div></div>
          <div class="ui-field span2" v-else-if="form.scope === 'custom_phones'"><label class="ui-label">Phone numbers <span class="ui-opt">comma or line separated</span></label><textarea class="ui-textarea" rows="3" v-model="form.scope_param" @input="preview = null"></textarea></div>
          <div class="ui-field" v-else><label class="ui-label">Template <span class="ui-opt">optional</span></label><div class="ui-select-wrap"><select class="ui-select" v-model="form.template" @change="applyTemplate"><option value="">None</option><option v-for="t in templates" :key="t.id" :value="String(t.id)">{{ t.name }}</option></select></div></div>
          <div class="ui-field span2">
            <label class="ui-label">Message <em>*</em> <span class="ui-opt">{name} inserts the parent’s name</span></label>
            <textarea class="ui-textarea" rows="5" v-model="form.body" maxlength="480"></textarea>
            <p class="ui-hint right">{{ form.body.length }} chars · {{ segs }} SMS segment{{ segs > 1 ? 's' : '' }} per recipient</p>
          </div>
        </div>
      </fieldset>
      <div v-if="preview" class="aud">
        <b>{{ preview.count }} recipient{{ preview.count === 1 ? '' : 's' }}</b>
        <span v-for="s in preview.sample" :key="s.phone" class="chip">{{ s.name || s.phone }}</span><span v-if="preview.count > preview.sample.length" class="chip more">+{{ preview.count - preview.sample.length }}</span>
      </div>
      <template #footer>
        <template v-if="current?.status !== 'sent'">
          <button class="ui-btn ui-btn-ghost" :disabled="saving" @click="saveDraft()">Save draft</button>
          <button class="ui-btn ui-btn-ghost" :disabled="saving" @click="previewAudience"><i class="fa-solid fa-users"></i> Preview audience</button>
          <button class="ui-btn ui-btn-green" :disabled="sending || saving" @click="send"><span v-if="sending" class="ui-spin"></span><template v-else><i class="fa-solid fa-paper-plane"></i> Send now</template></button>
        </template>
        <button v-else class="ui-btn ui-btn-ghost" @click="panel = false">Close</button>
      </template>
    </SidePanel>

    <!-- Template editor -->
    <SidePanel :open="tplOpen" :title="tplEditing ? 'Edit SMS template' : 'New SMS template'" subtitle="Reusable message with placeholders for parents and staff" @close="tplOpen = false">
      <div class="formgrid">
        <div class="ui-field span2"><label class="ui-label">Template name <em>*</em></label><input class="ui-input" v-model="tplForm.name" placeholder="e.g. Fees reminder" /></div>
        <div class="ui-field span2"><label class="ui-label">Description</label><input class="ui-input" v-model="tplForm.description" placeholder="When should this template be used?" /></div>
        <div class="ui-field span2"><label class="ui-label">Message body <em>*</em></label><textarea class="ui-textarea" rows="6" v-model="tplForm.body" placeholder="Dear {name}, your child's outstanding balance is {balance}."></textarea><p class="ui-hint">Placeholders: {name}, {student_name}, {class_name}, {balance}, {school_name}, {date}</p></div>
        <label class="ui-check span2"><input type="checkbox" v-model="tplForm.is_active" /><span class="box"><i class="fa-solid fa-check"></i></span><span class="txt">Active — available when composing campaigns</span></label>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" @click="tplOpen = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" :disabled="tplSaving" @click="saveTemplate"><span v-if="tplSaving" class="ui-spin"></span><template v-else>{{ tplEditing ? 'Save changes' : 'Create template' }}</template></button>
      </template>
    </SidePanel>

    <!-- Delivery detail -->
    <SidePanel :open="msgOpen" :title="msg?.recipient_name || msg?.phone || 'Delivery record'" :subtitle="msg ? `${msg.phone} · ${fmtDateTime(msg.created_at)}` : ''" @close="msgOpen = false">
      <template v-if="msg">
        <dl class="ui-kv">
          <dt>Status</dt><dd><span class="ui-badge" :class="tone[msg.status] || 'ui-badge-grey'">{{ msg.status_display || msg.status }}</span></dd>
          <dt>Campaign</dt><dd>{{ msg.campaign_name }}</dd>
          <dt>Phone</dt><dd>{{ msg.phone }}</dd>
          <dt>Queued</dt><dd>{{ fmtDateTime(msg.created_at) }}</dd>
          <dt>Sent</dt><dd>{{ msg.sent_at ? fmtDateTime(msg.sent_at) : '—' }}</dd>
          <dt>Provider ref</dt><dd>{{ msg.provider_id || '—' }}</dd>
        </dl>
        <h4 class="sec">Message</h4>
        <p class="msg-body">{{ msg.body }}</p>
        <template v-if="msg.provider_response">
          <h4 class="sec">Provider response</h4>
          <p class="provider">{{ msg.provider_response }}</p>
        </template>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.mod-tabs { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:14px; }
.mod-tabs button { display:inline-flex; align-items:center; gap:7px; height:38px; padding:0 14px; border-radius:10px; border:1.5px solid var(--nis-line); background:#fff; color:var(--nis-ink-2); font:inherit; font-size:13px; font-weight:700; cursor:pointer; }
.mod-tabs button:hover { border-color:var(--nis-line-2); }
.mod-tabs button.on { background:var(--nis-brand); border-color:var(--nis-brand); color:#fff; }
.mod-tabs button span { display:inline-grid; place-items:center; min-width:18px; height:18px; padding:0 5px; border-radius:999px; background:var(--nis-bg); color:var(--nis-muted); font-size:10px; font-weight:800; }
.mod-tabs button.on span { background:rgba(255,255,255,.18); color:#fff; }
.sub { font-size:12.5px; color:var(--nis-muted); } .fail { color:var(--nis-danger); }
.body-preview { display:block; font-size:13px; color:var(--nis-ink-2); max-width:460px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.mono { font-family:var(--nis-font-mono); font-size:12.5px; }
.fs { border:0; padding:0; margin:0; min-width:0; } .fs:disabled { opacity:.7; }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:12px; } .span2 { grid-column:1/-1; } .right { text-align:right; }
.aud { margin-top:16px; padding:12px 14px; border-radius:12px; background:var(--nis-green-soft); border:1px solid #bfe3cf; display:flex; flex-wrap:wrap; gap:6px; align-items:center; font-size:13px; } .aud b { margin-right:6px; color:var(--nis-green-dark); }
.chip { background:#fff; border:1px solid #bfe3cf; border-radius:999px; padding:2px 10px; font-size:12px; } .chip.more { color:var(--nis-muted); }
.sec { font-size:11.5px; font-weight:800; letter-spacing:1px; text-transform:uppercase; color:var(--nis-muted); margin:18px 0 10px; }
.msg-body { font-size:14px; line-height:1.6; color:var(--nis-ink); white-space:pre-wrap; background:var(--nis-surface-2); border:1px solid var(--nis-line); border-radius:12px; padding:12px 14px; }
.provider { font-size:12.5px; color:var(--nis-muted); background:var(--nis-surface-2); border:1px solid var(--nis-line); border-radius:10px; padding:10px 12px; word-break:break-word; }
.usage { display:flex; flex-direction:column; gap:14px; }
.u-cards { display:grid; grid-template-columns:repeat(auto-fit, minmax(190px, 1fr)); gap:12px; }
.u-card { padding:12px 16px; display:flex; flex-direction:column; gap:2px; } .u-card > span { font-size:10.5px; font-weight:800; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); }
.u-card b { font-size:24px; color:var(--nis-navy); } .u-card b small { font-size:12px; color:var(--nis-muted); font-weight:600; } .u-card > small { font-size:12px; color:var(--nis-muted); } .u-card em { font-style:normal; } .u-card em.bad { color:var(--nis-danger); font-weight:700; }
.u-split { display:grid; grid-template-columns:1fr 1fr; gap:12px; } @media (max-width:900px){ .u-split { grid-template-columns:1fr; } }
.u-box { padding:14px 16px; } .u-t { width:100%; border-collapse:collapse; font-size:13px; margin-top:8px; } .u-t th { text-align:left; font-size:10.5px; text-transform:uppercase; color:var(--nis-muted); padding:6px; border-bottom:1px solid var(--nis-line); } .u-t td { padding:6px; border-bottom:1px solid var(--nis-line); } .u-t .r { text-align:right; }
</style>
