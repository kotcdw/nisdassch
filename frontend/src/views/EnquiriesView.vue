<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '@/lib/api'
import { rows, fmtDate } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import Toolbar from '@/components/app/Toolbar.vue'
import SidePanel from '@/components/app/SidePanel.vue'

const toast = useToast()
const items = ref<any[]>([]); const loading = ref(true); const loadError = ref(''); const q = ref('')
const STAGES = [{ k: 'new', l: 'New', c: '#2340b0' }, { k: 'contacted', l: 'Contacted', c: '#d97706' }, { k: 'assessment', l: 'Assessment', c: '#0e7490' }, { k: 'offered', l: 'Offer made', c: '#7c3aed' }, { k: 'enrolled', l: 'Enrolled', c: '#1f7a4d' }]
const dateFrom = ref(''); const dateTo = ref('')
async function load() { loading.value = true; try { items.value = rows((await api.get('/enquiries/', { params: { page_size: 500, date_from: dateFrom.value || undefined, date_to: dateTo.value || undefined } })).data) } catch (e: any) { loadError.value = errMsg(e) } finally { loading.value = false } }
onMounted(load)
const filtered = computed(() => { const s = q.value.toLowerCase(); return items.value.filter(e => !s || e.student_name.toLowerCase().includes(s) || e.parent_name.toLowerCase().includes(s) || e.phone.includes(s)) })

const panel = ref(false); const cur = ref<any>(null); const note = ref(''); const saving = ref(false)
function open(e: any) { cur.value = { ...e }; note.value = ''; panel.value = true }
async function setStatus(s: string) { try { await api.patch(`/enquiries/${cur.value.id}/`, { status: s }); cur.value.status = s; toast.success(`Moved to ${s}`); await load() } catch (e) { toast.error(errMsg(e)) } }
async function addNote() {
  if (!note.value.trim()) return
  saving.value = true
  try { const stamp = new Date().toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }); const notes = `${cur.value.notes ? cur.value.notes + '\n' : ''}[${stamp}] ${note.value.trim()}`; await api.patch(`/enquiries/${cur.value.id}/`, { notes }); cur.value.notes = notes; note.value = ''; await load() }
  catch (e) { toast.error(errMsg(e)) } finally { saving.value = false }
}
const verified = (e: any) => /Phone verified by SMS: yes/.test(e.notes || '')

/* new walk-in / phone enquiry */
const createOpen = ref(false); const creating = ref(false)
const blank = () => ({ student_name: '', parent_name: '', phone: '', email: '', desired_class: '', source: 'Walk-in', status: 'new', notes: '' })
const newEnq = reactive<any>(blank())
function openNew() { Object.assign(newEnq, blank()); createOpen.value = true }
async function saveNew() {
  if (newEnq.student_name.trim().length < 2) return toast.error("Enter the student's name.")
  if (newEnq.parent_name.trim().length < 2) return toast.error('Enter the parent or guardian name.')
  if (newEnq.phone.replace(/\D/g, '').length < 9) return toast.error('Enter a valid phone number.')
  creating.value = true
  try {
    await api.post('/enquiries/', { ...newEnq, student_name: newEnq.student_name.trim(), parent_name: newEnq.parent_name.trim(), phone: newEnq.phone.trim() })
    toast.success('Enquiry recorded'); createOpen.value = false; await load()
  } catch (e) { toast.error(errMsg(e, 'Could not save the enquiry.')) } finally { creating.value = false }
}

/* offer, screening & documents */
const offerBusy = ref(false); const docBusy = ref(false); const docTitle = ref(''); const docFile = ref<File | null>(null)
async function sendOffer() {
  if (!cur.value || offerBusy.value) return
  offerBusy.value = true
  try {
    const { data } = await api.post(`/enquiries/${cur.value.id}/offer/`)
    cur.value = data.enquiry; toast.success('Admission offer sent to parent.'); await load()
  } catch (e) { toast.error(errMsg(e, 'Could not send the offer.')) } finally { offerBusy.value = false }
}
async function saveScreening() {
  if (!cur.value) return
  try {
    await api.patch(`/enquiries/${cur.value.id}/`, { screening_date: cur.value.screening_date || null })
    toast.success('Screening date saved'); await load()
  } catch (e) { toast.error(errMsg(e)) }
}
function onDocFile(e: Event) { docFile.value = (e.target as HTMLInputElement).files?.[0] || null }
async function uploadDoc() {
  if (!cur.value || !docFile.value || docBusy.value) return
  docBusy.value = true
  try {
    const fd = new FormData()
    fd.append('enquiry', String(cur.value.id)); fd.append('title', docTitle.value.trim() || docFile.value.name); fd.append('file', docFile.value)
    await api.post('/enquiry-documents/', fd)
    const { data } = await api.get(`/enquiries/${cur.value.id}/`)
    cur.value = data; docTitle.value = ''; docFile.value = null; toast.success('Document uploaded'); await load()
  } catch (e) { toast.error(errMsg(e, 'Could not upload the document.')) } finally { docBusy.value = false }
}
</script>

<template>
  <div>
    <PageHeader eyebrow="Admissions" title="Enquiries & applications">
      <button class="ui-btn ui-btn-primary" @click="openNew"><i class="fa-solid fa-plus"></i> New enquiry</button>
    </PageHeader>
    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else>
      <Toolbar v-model="q" placeholder="Search student, parent or phone…">
        <label class="dt">From <input class="pill" type="date" v-model="dateFrom" @change="load" /></label>
        <label class="dt">To <input class="pill" type="date" v-model="dateTo" @change="load" /></label>
        <button v-if="dateFrom || dateTo" class="pill" @click="dateFrom = ''; dateTo = ''; load()"><i class="fa-solid fa-xmark"></i> Any date</button>
        <span class="spacer"></span><span class="count">{{ filtered.length }} shown</span>
      </Toolbar>
      <div v-if="loading" class="ui-card loading"><i class="fa-solid fa-circle-notch fa-spin"></i> Loading enquiries…</div>
      <div v-else class="ui-card tbl" data-tour="enq.board">
        <table><thead><tr><th>Student</th><th>Parent</th><th>Phone</th><th>Class</th><th>Source</th><th>Received</th><th>Status</th></tr></thead>
        <tbody><tr v-if="!filtered.length"><td colspan="7" class="none">No enquiries match these filters.</td></tr><tr v-for="e in filtered" :key="e.id" @click="open(e)"><td><b>{{ e.student_name }}</b></td><td>{{ e.parent_name }}</td><td>{{ e.phone }}</td><td>{{ e.desired_class || '—' }}</td><td>{{ e.source }}</td><td>{{ fmtDate(e.created_at) }}</td><td><span class="ui-badge" :style="{ background: (STAGES.find(s => s.k === e.status)?.c || '#5b6478') + '22', color: STAGES.find(s => s.k === e.status)?.c || '#5b6478' }">{{ e.status_display || e.status }}</span></td></tr></tbody></table>
      </div>
    </template>

    <SidePanel :open="panel" :title="cur?.student_name || ''" :subtitle="cur ? `ENQ-${String(cur.id).padStart(5, '0')} · received ${fmtDate(cur.created_at)}` : ''" @close="panel = false">
      <template v-if="cur">
        <div class="stages"><button v-for="s in STAGES" :key="s.k" :class="{ on: cur.status === s.k }" :style="{ '--c': s.c }" @click="setStatus(s.k)">{{ s.l }}</button></div>
        <dl class="ui-kv mt"><dt>Parent / guardian</dt><dd>{{ cur.parent_name }}</dd><dt>Phone</dt><dd><a :href="'tel:' + cur.phone">{{ cur.phone }}</a> <span v-if="verified(cur)" class="ui-badge ui-badge-green">Verified</span></dd><dt>Email</dt><dd>{{ cur.email || '—' }}</dd><dt>Desired class</dt><dd>{{ cur.desired_class || '—' }}</dd><dt>Source</dt><dd>{{ cur.source || '—' }}</dd><dt>Assigned to</dt><dd>{{ cur.assigned_to_name || 'Unassigned' }}</dd><dt>Offer sent</dt><dd>{{ cur.offer_sent_at ? fmtDate(cur.offer_sent_at) : 'Not yet' }}</dd></dl>
        <div class="screening"><label class="ui-label">Screening / interview date</label><input class="ui-input" type="datetime-local" v-model="cur.screening_date" @change="saveScreening" /></div>
        <div class="doc-box">
          <h4 class="sec">Application documents</h4>
          <p v-if="!cur.documents?.length" class="ui-hint">No documents uploaded.</p>
          <ul v-else class="doc-list"><li v-for="d in cur.documents" :key="d.id"><a :href="d.file" target="_blank" rel="noopener"><i class="fa-solid fa-paperclip"></i> {{ d.title }}</a><small>{{ fmtDate(d.uploaded_at) }}</small></li></ul>
          <div class="doc-upload">
            <input class="ui-input" v-model="docTitle" placeholder="Document title" />
            <input class="ui-input" type="file" @change="onDocFile" />
            <button class="ui-btn ui-btn-ghost sm" :disabled="!docFile || docBusy" @click="uploadDoc"><i class="fa-solid fa-upload"></i> Upload</button>
          </div>
        </div>
        <h4 class="sec">Notes & history</h4>
        <pre class="notes">{{ cur.notes || 'No notes yet.' }}</pre>
        <div class="addnote"><input class="ui-input" v-model="note" placeholder="Add a note (call outcome, visit date…)" @keyup.enter="addNote" /><button class="ui-btn ui-btn-primary" :disabled="saving" @click="addNote">Add</button></div>
        <div class="row mt">
          <button class="ui-btn ui-btn-ghost danger sm" v-if="cur.status !== 'declined'" @click="setStatus('declined')">Mark declined</button>
          <button v-if="cur.status !== 'enrolled'" class="ui-btn ui-btn-primary sm" :disabled="offerBusy" @click="sendOffer"><i class="fa-solid fa-envelope-open-text"></i> {{ offerBusy ? 'Sending…' : 'Send offer' }}</button>
          <a :href="'https://wa.me/' + cur.phone.replace(/\D/g, '')" target="_blank" class="ui-btn ui-btn-green sm"><i class="fa-brands fa-whatsapp"></i> WhatsApp</a>
        </div>
      </template>
    </SidePanel>

    <SidePanel :open="createOpen" title="New enquiry" subtitle="Record a walk-in, phone or referral enquiry" @close="createOpen = false">
      <div class="formgrid">
        <div class="ui-field"><label class="ui-label">Student name <em>*</em></label><input class="ui-input" v-model="newEnq.student_name" placeholder="e.g. Kofi Mensah" /></div>
        <div class="ui-field"><label class="ui-label">Parent / guardian <em>*</em></label><input class="ui-input" v-model="newEnq.parent_name" placeholder="Full name" /></div>
        <div class="ui-field"><label class="ui-label">Phone <em>*</em></label><input class="ui-input" v-model="newEnq.phone" type="tel" inputmode="tel" placeholder="024 123 4567" /></div>
        <div class="ui-field"><label class="ui-label">Email</label><input class="ui-input" v-model="newEnq.email" type="email" placeholder="Optional" /></div>
        <div class="ui-field"><label class="ui-label">Desired class</label><input class="ui-input" v-model="newEnq.desired_class" placeholder="e.g. JHS 1" /></div>
        <div class="ui-field"><label class="ui-label">Source</label>
          <div class="ui-select-wrap"><select class="ui-select" v-model="newEnq.source"><option v-for="s in ['Walk-in','Phone','WhatsApp','Facebook','Referral','Website']" :key="s" :value="s">{{ s }}</option></select></div>
        </div>
        <div class="ui-field span2"><label class="ui-label">Initial note</label><textarea class="ui-textarea" rows="3" v-model="newEnq.notes" placeholder="What did the parent ask about?"></textarea></div>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-ghost" @click="createOpen = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" :disabled="creating" @click="saveNew"><span v-if="creating" class="ui-spin"></span><template v-else>Save enquiry</template></button>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.loading { display:flex; align-items:center; justify-content:center; gap:10px; padding:48px 16px; color:var(--nis-muted); font-size:14px; }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:12px; } .span2 { grid-column:1/-1; }
.screening { margin-top:12px; display:flex; flex-direction:column; gap:5px; }
.doc-box { margin-top:4px; }
.doc-list { list-style:none; display:flex; flex-direction:column; gap:6px; margin-bottom:8px; }
.doc-list li { display:flex; justify-content:space-between; align-items:center; font-size:13px; }
.doc-list a { color:var(--nis-brand); text-decoration:none; font-weight:600; }
.doc-upload { display:grid; grid-template-columns:1fr 1fr auto; gap:6px; align-items:center; }
.doc-upload .ui-input { height:36px; font-size:12px; }
.none { text-align:center; color:#c3cad8; padding:14px; }
.tbl { overflow:auto; } table { width:100%; border-collapse:collapse; font-size:13.5px; } th { text-align:left; font-size:11px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); padding:10px 12px; border-bottom:1px solid var(--nis-line); background:var(--nis-surface-2); } td { padding:10px 12px; border-bottom:1px solid var(--nis-line); } tbody tr { cursor:pointer; } tbody tr:hover td { background:#f8f9fc; }
.stages { display:flex; flex-wrap:wrap; gap:6px; } .stages button { height:32px; padding:0 12px; border-radius:999px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:12.5px; font-weight:700; color:var(--nis-muted); cursor:pointer; } .stages button.on { background:var(--c); border-color:var(--c); color:#fff; }
.mt { margin-top:16px; } .sec { font-size:11.5px; font-weight:800; letter-spacing:1px; text-transform:uppercase; color:var(--nis-muted); margin:18px 0 10px; }
.notes { font:inherit; font-size:13px; white-space:pre-wrap; background:var(--nis-surface-2); border:1px solid var(--nis-line); border-radius:12px; padding:12px; color:var(--nis-ink-2); max-height:220px; overflow:auto; }
.addnote { display:flex; gap:8px; margin-top:10px; } .row { display:flex; gap:8px; justify-content:space-between; } .ui-btn.sm { height:36px; padding:0 14px; font-size:13px; } .danger { color:var(--nis-danger); border-color:#f5c2c0; }
a { color:var(--nis-brand); }
.dt { display:inline-flex; align-items:center; gap:6px; font-size:12.5px; color:var(--nis-muted); font-weight:600; } .dt .pill { padding:0 10px; }
</style>
