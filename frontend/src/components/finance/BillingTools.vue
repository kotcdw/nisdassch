<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '@/lib/api'
import { rows, ghs, fmtDate, fmtDateTime, today } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { downloadFile, openPdf } from '@/lib/download'
import ExportMenu from '@/components/app/ExportMenu.vue'

const props = defineProps<{ tab: 'collections' | 'plans' | 'late_fees' | 'optional' }>()
const emit = defineEmits<{ (e: 'changed'): void }>()
const toast = useToast()

const terms = ref<any[]>([]); const classes = ref<any[]>([]); const feeItems = ref<any[]>([]); const students = ref<any[]>([])
async function loadLookups() {
  const [t, c, f] = await Promise.all([api.get('/terms/'), api.get('/classes/?page_size=200'), api.get('/fee-items/?page_size=300')])
  terms.value = rows(t.data); classes.value = rows(c.data); feeItems.value = rows(f.data)
  if (!plan.term) plan.term = String((terms.value.find(x => x.is_current) || terms.value[0] || {}).id || '')
}
const termName = (t: any) => `${t.name_display || t.get_name_display || t.name} ${t.academic_year_name || ''}`.trim()

// ───────── collections ─────────
const col = reactive({ date_from: today(), date_to: today(), group: 'detail' })
const colData = ref<any>(null); const colBusy = ref(false)
function colParams() { const p: any = { group: col.group }; if (col.date_from) p.date_from = col.date_from; if (col.date_to) p.date_to = col.date_to; if (!col.date_from && !col.date_to) p.all = 1; return p }
async function loadCollections() {
  colBusy.value = true
  try { colData.value = (await api.get('/billing/collections/', { params: colParams() })).data } catch (e) { toast.error(errMsg(e)) } finally { colBusy.value = false }
}
function colQuick(which: string) {
  const d = new Date(); const iso = (x: Date) => x.toISOString().slice(0, 10)
  if (which === 'today') { col.date_from = col.date_to = today() }
  if (which === 'week') { const s = new Date(d); s.setDate(d.getDate() - ((d.getDay() + 6) % 7)); col.date_from = iso(s); col.date_to = today() }
  if (which === 'month') { col.date_from = iso(new Date(d.getFullYear(), d.getMonth(), 1)); col.date_to = today() }
  loadCollections()
}
async function colFile(file: string) {
  try { if (file === 'print') await openPdf('/billing/collections/', colParams()); else await downloadFile('/billing/collections/', { ...colParams(), file }, 'collections') } catch (e) { toast.error(errMsg(e)) }
}

// ───────── instalments & late fees ─────────
const plan = reactive({ term: '' })
const installments = ref<any[]>([]); const newInst = reactive({ label: '', due_date: '', percent: '' })
const planTotal = computed(() => installments.value.reduce((a, r) => a + Number(r.percent || 0), 0))
async function loadPlan() {
  if (!plan.term) return
  installments.value = rows((await api.get('/fee-installments/', { params: { term: plan.term } })).data)
}
async function addInst() {
  if (!newInst.label || !newInst.due_date || !(Number(newInst.percent) > 0)) return toast.error('Enter a label, due date and share (%).')
  try { await api.post('/fee-installments/', { ...newInst, term: plan.term }); Object.assign(newInst, { label: '', due_date: '', percent: '' }); await loadPlan(); toast.success('Instalment added') } catch (e) { toast.error(errMsg(e)) }
}
async function patchInst(r: any) { try { await api.patch(`/fee-installments/${r.id}/`, { label: r.label, due_date: r.due_date, percent: r.percent }); toast.success('Saved') } catch (e) { toast.error(errMsg(e)); loadPlan() } }
async function delInst(r: any) { if (!confirm(`Remove "${r.label}"?`)) return; try { await api.delete(`/fee-installments/${r.id}/`); await loadPlan() } catch (e) { toast.error(errMsg(e)) } }

const rules = ref<any[]>([]); const newRule = reactive({ name: 'Late payment fee', kind: 'fixed', value: '', grace_days: 7 })
async function loadRules() { rules.value = rows((await api.get('/late-fee-rules/')).data) }
async function addRule() {
  if (!(Number(newRule.value) > 0)) return toast.error('Enter the fine amount or percent.')
  try { await api.post('/late-fee-rules/', { ...newRule, is_active: true }); newRule.value = ''; await loadRules(); toast.success('Rule added') } catch (e) { toast.error(errMsg(e)) }
}
async function patchRule(r: any) { try { await api.patch(`/late-fee-rules/${r.id}/`, { name: r.name, kind: r.kind, value: r.value, grace_days: r.grace_days, is_active: r.is_active }); toast.success('Saved') } catch (e) { toast.error(errMsg(e)); loadRules() } }
async function delRule(r: any) { if (!confirm(`Delete "${r.name}"?`)) return; try { await api.delete(`/late-fee-rules/${r.id}/`); await loadRules() } catch (e) { toast.error(errMsg(e)) } }
const preview = ref<any>(null); const lateBusy = ref(false)
async function previewLate() { lateBusy.value = true; try { preview.value = (await api.get('/billing/late-fees/')).data } catch (e) { toast.error(errMsg(e)) } finally { lateBusy.value = false } }
async function applyLate() {
  if (!preview.value?.count || !confirm(`Add late fees to ${preview.value.count} bill(s), ${ghs(preview.value.total)} in total?`)) return
  lateBusy.value = true
  try { const { data } = await api.post('/billing/late-fees/'); toast.success(`Late fees added to ${data.charged} bill(s)`); preview.value = null; emit('changed'); loadRules() } catch (e) { toast.error(errMsg(e)) } finally { lateBusy.value = false }
}

// ───────── optional fees ─────────
const optItems = computed(() => feeItems.value.filter(f => f.is_optional))
const opt = reactive({ item: '', student: '', school_class: '', q: '' })
const subs = ref<any[]>([])
async function loadSubs() { subs.value = opt.item ? rows((await api.get('/student-fee-items/', { params: { fee_item: opt.item } })).data) : [] }
async function loadStudents() { if (!students.value.length) students.value = rows((await api.get('/students/?page_size=1000')).data) }
const studentMatches = computed(() => {
  const s = opt.q.trim().toLowerCase(); if (s.length < 2) return []
  const have = new Set(subs.value.map(x => x.student))
  return students.value.filter(x => !have.has(x.id) && (x.full_name?.toLowerCase().includes(s) || x.admission_no?.toLowerCase().includes(s))).slice(0, 8)
})
async function addSub(st: any) {
  try { await api.post('/student-fee-items/', { student: st.id, fee_item: opt.item }); opt.q = ''; await loadSubs(); toast.success(`${st.full_name} added`) } catch (e) { toast.error(errMsg(e)) }
}
async function addClass() {
  if (!opt.school_class) return toast.error('Choose a class.')
  try { const { data } = await api.post('/student-fee-items/bulk/', { fee_item: opt.item, school_class: opt.school_class }); toast.success(`${data.added} student(s) added`); await loadSubs() } catch (e) { toast.error(errMsg(e)) }
}
async function removeSub(r: any) { try { await api.delete(`/student-fee-items/${r.id}/`); await loadSubs() } catch (e) { toast.error(errMsg(e)) } }

async function init() {
  try {
    if (!terms.value.length) await loadLookups()
    if (props.tab === 'collections') await loadCollections()
    if (props.tab === 'plans') await loadPlan()
    if (props.tab === 'late_fees') await loadRules()
    if (props.tab === 'optional') { await loadStudents(); if (!opt.item && optItems.value.length) opt.item = String(optItems.value[0].id); await loadSubs() }
  } catch (e) { toast.error(errMsg(e)) }
}
watch(() => props.tab, init)
onMounted(init)
</script>

<template>
  <div class="bt">
    <!-- COLLECTIONS -->
    <template v-if="tab === 'collections'">
      <section class="ui-card pad">
        <div class="frm">
          <div class="ui-field"><label class="ui-label">From</label><input class="ui-input" type="date" v-model="col.date_from" @change="loadCollections" /></div>
          <div class="ui-field"><label class="ui-label">To</label><input class="ui-input" type="date" v-model="col.date_to" @change="loadCollections" /></div>
          <div class="ui-field"><label class="ui-label">Show</label><div class="ui-select-wrap"><select class="ui-select" v-model="col.group" @change="loadCollections">
            <option value="detail">Every receipt</option><option value="day">By day</option><option value="method">By payment method</option>
            <option value="cashier">By cashier</option><option value="class">By class</option><option value="term">By term</option></select></div></div>
        </div>
        <div class="row">
          <button class="pill" @click="colQuick('today')">Today</button><button class="pill" @click="colQuick('week')">This week</button><button class="pill" @click="colQuick('month')">This month</button>
          <span class="grow"></span>
          <ExportMenu @pick="colFile" />
        </div>
      </section>
      <div v-if="colBusy" class="ui-hint">Loading…</div>
      <template v-else-if="colData">
        <div class="kpis">
          <div class="ui-card kpi"><small>Cash received</small><b>{{ ghs(colData.cash_total) }}</b><em>money that actually came in, less refunds paid out</em></div>
          <div class="ui-card kpi"><small>Receipts</small><b>{{ colData.count }}</b></div>
          <div v-for="m in colData.by_method" :key="m.method" class="ui-card kpi"><small>{{ m.method }}</small><b>{{ ghs(m.amount) }}</b></div>
        </div>
        <div class="ui-card tbl">
          <table v-if="colData.group === 'detail'">
            <thead><tr><th>Time</th><th>Receipt</th><th>Student</th><th>Kind</th><th>Method</th><th>Cashier</th><th class="r">Amount</th></tr></thead>
            <tbody>
              <tr v-for="(l, i) in colData.lines" :key="i"><td>{{ fmtDateTime(l.date) }}</td><td class="mono">{{ l.receipt_no }}</td><td>{{ l.student }}<small>{{ l.class_name }} · {{ l.invoice }}</small></td><td>{{ l.kind }}</td><td>{{ l.method }}<small v-if="l.reference">{{ l.reference }}</small></td><td>{{ l.cashier }}</td><td class="r" :class="{ out: Number(l.amount) < 0 }"><b>{{ ghs(l.amount) }}</b></td></tr>
              <tr v-if="!colData.lines.length"><td colspan="7" class="ui-hint">No money received in these dates.</td></tr>
            </tbody>
          </table>
          <table v-else>
            <thead><tr><th>{{ colData.group === 'day' ? 'Day' : colData.group[0].toUpperCase() + colData.group.slice(1) }}</th><th class="r">Receipts</th><th class="r">Amount</th></tr></thead>
            <tbody>
              <tr v-for="g in colData.groups" :key="g.label"><td>{{ colData.group === 'day' ? fmtDate(g.label) : g.label }}</td><td class="r">{{ g.count }}</td><td class="r"><b>{{ ghs(g.amount) }}</b></td></tr>
              <tr v-if="!colData.groups.length"><td colspan="3" class="ui-hint">No money received in these dates.</td></tr>
            </tbody>
          </table>
        </div>
      </template>
    </template>

    <!-- INSTALMENT PLANS -->
    <template v-if="tab === 'plans'">
        <section class="ui-card pad narrow">
          <div class="ui-field"><label class="ui-label">Term</label><div class="ui-select-wrap"><select class="ui-select" v-model="plan.term" @change="loadPlan"><option v-for="t in terms" :key="t.id" :value="String(t.id)">{{ termName(t) }}</option></select></div></div>
          <table class="mini">
            <thead><tr><th>Part</th><th>Due date</th><th>Share %</th><th></th></tr></thead>
            <tbody>
              <tr v-for="r in installments" :key="r.id">
                <td><input class="ui-input xs" v-model="r.label" @blur="patchInst(r)" /></td>
                <td><input class="ui-input xs" type="date" v-model="r.due_date" @change="patchInst(r)" /></td>
                <td><input class="ui-input xs" v-model="r.percent" @blur="patchInst(r)" /></td>
                <td><button class="ui-btn ui-btn-ghost xs" title="Remove" @click="delInst(r)"><i class="fa-regular fa-trash-can"></i></button></td>
              </tr>
              <tr v-if="!installments.length"><td colspan="4" class="ui-hint">No plan: the whole bill is due on its due date.</td></tr>
            </tbody>
            <tfoot v-if="installments.length"><tr><td colspan="2">Total</td><td :class="{ out: planTotal !== 100 }">{{ planTotal }}%</td><td></td></tr></tfoot>
          </table>
          <p v-if="installments.length && planTotal !== 100" class="ui-hint out">The parts add up to {{ planTotal }}%. Make them 100% so the whole bill falls due.</p>
          <div class="add">
            <input class="ui-input" v-model="newInst.label" placeholder="e.g. First instalment" />
            <input class="ui-input" type="date" v-model="newInst.due_date" />
            <input class="ui-input" v-model="newInst.percent" placeholder="%" inputmode="decimal" />
            <button class="ui-btn ui-btn-primary" @click="addInst"><i class="fa-solid fa-plus"></i> Add</button>
          </div>
        </section>
    </template>

    <!-- LATE FEES -->
    <template v-if="tab === 'late_fees'">
        <section class="ui-card pad">
          <h3 class="ui-h2">Late payment fees</h3>
          <table class="mini">
            <thead><tr><th>Name</th><th>Type</th><th>Value</th><th>Grace days</th><th>On</th><th></th></tr></thead>
            <tbody>
              <tr v-for="r in rules" :key="r.id">
                <td><input class="ui-input xs" v-model="r.name" @blur="patchRule(r)" /></td>
                <td><select class="ui-select xs" v-model="r.kind" @change="patchRule(r)"><option value="fixed">GHS</option><option value="percent">% of overdue</option></select></td>
                <td><input class="ui-input xs" v-model="r.value" @blur="patchRule(r)" /></td>
                <td><input class="ui-input xs" type="number" min="0" v-model.number="r.grace_days" @blur="patchRule(r)" /></td>
                <td><input type="checkbox" v-model="r.is_active" @change="patchRule(r)" /></td>
                <td><button class="ui-btn ui-btn-ghost xs" :disabled="r.charged > 0" title="Delete" @click="delRule(r)"><i class="fa-regular fa-trash-can"></i></button></td>
              </tr>
              <tr v-if="!rules.length"><td colspan="6" class="ui-hint">No late fee rules.</td></tr>
            </tbody>
          </table>
          <div class="add">
            <input class="ui-input" v-model="newRule.name" />
            <select class="ui-select" v-model="newRule.kind"><option value="fixed">Fixed GHS</option><option value="percent">% of overdue</option></select>
            <input class="ui-input" v-model="newRule.value" placeholder="Value" inputmode="decimal" />
            <button class="ui-btn ui-btn-primary" @click="addRule"><i class="fa-solid fa-plus"></i> Add</button>
          </div>
          <div class="row mt">
            <button class="ui-btn ui-btn-ghost" :disabled="lateBusy || !rules.length" @click="previewLate"><i class="fa-solid fa-magnifying-glass"></i> Check who is late</button>
            <button v-if="preview?.count" class="ui-btn ui-btn-primary" :disabled="lateBusy" @click="applyLate"><i class="fa-solid fa-gavel"></i> Add {{ preview.count }} late fee(s)</button>
          </div>
          <div v-if="preview">
            <p v-if="!preview.count" class="ui-hint">No bill is due a late fee today.</p>
            <table v-else class="mini">
              <thead><tr><th>Student</th><th>Missed</th><th class="r">Behind</th><th class="r">Fine</th></tr></thead>
              <tbody><tr v-for="r in preview.rows" :key="r.invoice + r.due_date"><td>{{ r.student }}<small>{{ r.number }}</small></td><td>{{ r.due }}<small>{{ fmtDate(r.due_date) }}</small></td><td class="r">{{ ghs(r.behind) }}</td><td class="r"><b>{{ ghs(r.amount) }}</b></td></tr></tbody>
            </table>
          </div>
        </section>
    </template>

    <!-- OPTIONAL FEES -->
    <template v-if="tab === 'optional'">
      <section class="ui-card pad">
        <p v-if="!optItems.length" class="ui-alert ui-alert-warning">No fee item is marked optional yet.</p>
        <template v-else>
          <div class="frm">
            <div class="ui-field"><label class="ui-label">Fee item</label><div class="ui-select-wrap"><select class="ui-select" v-model="opt.item" @change="loadSubs"><option v-for="f in optItems" :key="f.id" :value="String(f.id)">{{ f.name }} · {{ ghs(f.amount) }}</option></select></div></div>
            <div class="ui-field pick"><label class="ui-label">Add a student</label><input class="ui-input" v-model="opt.q" placeholder="Type a name or admission no." />
              <ul v-if="studentMatches.length" class="drop"><li v-for="st in studentMatches" :key="st.id" @click="addSub(st)">{{ st.full_name }} <small>{{ st.admission_no }} · {{ st.class_name }}</small></li></ul></div>
            <div class="ui-field"><label class="ui-label">Or a whole class</label><div class="row"><div class="ui-select-wrap grow"><select class="ui-select" v-model="opt.school_class"><option value="">Choose…</option><option v-for="c in classes" :key="c.id" :value="c.id">{{ c.name }}</option></select></div><button class="ui-btn ui-btn-ghost" @click="addClass">Add class</button></div></div>
          </div>
          <table class="mini">
            <thead><tr><th>Student</th><th>Class</th><th class="r">Fee</th><th></th></tr></thead>
            <tbody>
              <tr v-for="r in subs" :key="r.id"><td>{{ r.student_name }}<small>{{ r.student_admission }}</small></td><td>{{ r.class_name }}</td><td class="r">{{ ghs(r.fee_amount) }}</td><td><button class="ui-btn ui-btn-ghost xs" title="Remove" @click="removeSub(r)"><i class="fa-solid fa-xmark"></i></button></td></tr>
              <tr v-if="!subs.length"><td colspan="4" class="ui-hint">Nobody takes this fee yet.</td></tr>
            </tbody>
          </table>
          <p class="ui-hint">{{ subs.length }} student(s). New bills include this fee for them; bills already issued are not changed.</p>
        </template>
      </section>
    </template>
  </div>
</template>

<style scoped>
.narrow { max-width:760px; }
.pad { padding:16px 18px; }
.frm { display:grid; grid-template-columns:repeat(auto-fit, minmax(200px, 1fr)); gap:12px; }
.row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-top:10px; }
.grow { flex:1; }
.mt { margin-top:14px; }
.kpis { display:grid; grid-template-columns:repeat(auto-fill, minmax(170px, 1fr)); gap:12px; margin:14px 0; }
.kpi { padding:12px 14px; } .kpi small { display:block; font-size:11px; color:var(--nis-muted); text-transform:uppercase; font-weight:700; } .kpi b { font-size:20px; color:var(--nis-navy); } .kpi em { display:block; font-size:11px; color:var(--nis-muted); font-style:normal; }
.tbl { overflow:auto; }
table { width:100%; border-collapse:collapse; font-size:13px; }
th, td { padding:8px 10px; border-bottom:1px solid var(--nis-line); text-align:left; vertical-align:top; }
thead th { background:var(--nis-surface-2, #f5f7fb); color:var(--nis-navy); font-weight:700; font-size:12px; }
td small { display:block; color:var(--nis-muted); font-size:11px; }
tfoot td { font-weight:800; }
.mini { margin-top:10px; } .mini td { padding:5px 6px; }
.r { text-align:right !important; white-space:nowrap; }
.out { color:#b91c1c; }
.mono { font-family:ui-monospace, monospace; font-size:12px; }
.grid2 { display:grid; grid-template-columns:repeat(auto-fit, minmax(380px, 1fr)); gap:14px; }
.add { display:grid; grid-template-columns:1.4fr 1fr .6fr auto; gap:8px; margin-top:12px; }
.pick { position:relative; }
.drop { position:absolute; z-index:5; top:100%; left:0; right:0; background:#fff; border:1px solid var(--nis-line-2); border-radius:10px; list-style:none; margin:4px 0 0; padding:4px; box-shadow:0 8px 24px rgba(0,0,0,.08); }
.drop li { padding:7px 10px; border-radius:8px; cursor:pointer; font-size:13px; } .drop li:hover { background:var(--nis-surface-2, #f5f7fb); } .drop small { color:var(--nis-muted); }
.pill { height:38px; padding:0 14px; border-radius:12px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:13px; font-weight:600; color:var(--nis-ink-2); cursor:pointer; display:inline-flex; align-items:center; gap:6px; } select.pill { padding-right:30px; appearance:auto; }
</style>
