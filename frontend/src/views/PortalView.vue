<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '@/lib/api'
import { ghs, fmtDate, fmtDateTime, initials } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import SidePanel from '@/components/app/SidePanel.vue'
import ExportMenu from '@/components/app/ExportMenu.vue'
import { exportDoc } from '@/lib/download'

const auth = useAuthStore()
const toast = useToast()
const data = ref<any>(null)
const loading = ref(true)
const refreshing = ref(false)
const error = ref('')
const selectedId = ref<number | null>(null)

async function load() {
  if (refreshing.value) return
  refreshing.value = true; error.value = ''
  try {
    const { data: d } = await api.get('/portal/children/')
    data.value = d
  } catch (e: any) {
    error.value = e?.response?.status === 401
      ? 'Please sign in to view your family portal.'
      : 'Could not load your portal right now. Please try again.'
  } finally { loading.value = false; refreshing.value = false }
}
onMounted(load)

const children = computed<any[]>(() => data.value?.children || [])
watch(children, list => {
  if (list.length && !list.some(c => c.id === selectedId.value)) selectedId.value = list[0].id
}, { immediate: true })
const selected = computed<any>(() => children.value.find(c => c.id === selectedId.value) || children.value[0] || null)
const termLabel = computed(() => data.value?.term ? `${data.value.term.name} · ${data.value.term.year}` : 'Current term')
const portalTitle = computed(() => auth.user?.role === 'student' ? 'Student portal' : 'Parent portal')
const pendingHomework = computed(() => (selected.value?.homework || []).filter((h: any) => ['pending', 'late'].includes(h.status)).length)
const resultsAvg = computed(() => {
  const rows = (selected.value?.results || []).filter((r: any) => r.percentage != null)
  if (!rows.length) return null
  return Math.round(rows.reduce((a: number, r: any) => a + Number(r.percentage), 0) / rows.length)
})

const pdfBusy = ref('')
async function downloadReportCard(r: any, format: string = 'pdf') {
  if (!selected.value || pdfBusy.value) return
  pdfBusy.value = `result-${r.id}`
  try { await exportDoc(`/results/report-card/${selected.value.id}/pdf/`, format, { exam: r.exam_id }, `report-card-${selected.value.admission_no.replace(/\//g, '-')}`) }
  catch (e) { toast.error(errMsg(e, 'Could not download the report card.')) } finally { pdfBusy.value = '' }
}
async function downloadReceipt(inv: any, format: string = 'pdf') {
  if (pdfBusy.value) return
  pdfBusy.value = `inv-${inv.id}`
  try { await exportDoc(`/invoices/${inv.id}/pdf/`, format, { kind: 'receipt' }, `receipt-${inv.number}`) }
  catch (e) { toast.error(errMsg(e, 'Could not download the receipt.')) } finally { pdfBusy.value = '' }
}

/* Parent online MoMo payment */
const payOpen = ref(false); const payTarget = ref<any>(null); const payBusy = ref(false)
const payForm = reactive({ phone: auth.user?.phone || '', provider: 'mtn' })
function openPay(inv: any) { payTarget.value = inv; payForm.phone = auth.user?.phone || ''; payForm.provider = 'mtn'; payOpen.value = true }
async function submitPay() {
  if (!payTarget.value || payBusy.value) return
  if (payForm.phone.replace(/\D/g, '').length < 9) { toast.error('Enter a valid mobile money number.'); return }
  payBusy.value = true
  try {
    const { data } = await api.post('/portal/pay/', { invoice: payTarget.value.id, phone: payForm.phone, provider: payForm.provider })
    toast.success(`Payment prompt sent · ref ${data.transaction_id}`)
    payOpen.value = false
  } catch (e) { toast.error(errMsg(e, 'Could not start the mobile money payment.')) } finally { payBusy.value = false }
}

/* Homework upload */
const hwOpen = ref(false); const hwTarget = ref<any>(null); const hwBusy = ref(false); const hwText = ref(''); const hwFile = ref<File | null>(null)
function openHw(h: any) { hwTarget.value = h; hwText.value = ''; hwFile.value = null; hwOpen.value = true }
function onHwFile(e: Event) { hwFile.value = (e.target as HTMLInputElement).files?.[0] || null }
async function submitHw() {
  if (!hwTarget.value || !selected.value || hwBusy.value) return
  if (!hwText.value.trim() && !hwFile.value) { toast.error('Write an answer or attach a file.'); return }
  hwBusy.value = true
  try {
    const fd = new FormData()
    fd.append('assignment', String(hwTarget.value.id)); fd.append('student', String(selected.value.id))
    fd.append('submission_text', hwText.value)
    if (hwFile.value) fd.append('attachment', hwFile.value)
    const { data } = await api.post('/portal/homework/submit/', fd)
    toast.success(`Homework ${data.status_display.toLowerCase()}.`)
    hwOpen.value = false; await load()
  } catch (e) { toast.error(errMsg(e, 'Could not submit the homework.')) } finally { hwBusy.value = false }
}

/* Online quizzes */
const quizOpen = ref(false); const quiz = ref<any>(null); const quizBusy = ref(false); const quizAnswers = ref<number[]>([])
async function openQuiz(q: any) {
  if (!selected.value) return
  quizBusy.value = true
  try {
    const { data } = await api.get(`/portal/quizzes/${q.id}/`, { params: { student: selected.value.id } })
    if (data.attempted) { toast.success(`Already submitted · score ${data.score}/${data.max_score}`); return }
    quiz.value = data; quizAnswers.value = new Array(data.questions.length).fill(-1); quizOpen.value = true
  } catch (e) { toast.error(errMsg(e, 'Could not load the quiz.')) } finally { quizBusy.value = false }
}
async function submitQuiz() {
  if (!quiz.value || quizBusy.value) return
  if (quizAnswers.value.some(a => a < 0)) { toast.error('Answer every question before submitting.'); return }
  quizBusy.value = true
  try {
    const { data } = await api.post(`/portal/quizzes/${quiz.value.id}/submit/`, { student: selected.value.id, answers: quizAnswers.value })
    toast.success(`Quiz submitted · score ${data.score}/${data.max_score}`)
    quizOpen.value = false; await load()
  } catch (e) { toast.error(errMsg(e, 'Could not submit the quiz.')) } finally { quizBusy.value = false }
}
</script>

<template>
  <div v-if="loading" class="py-24 text-center text-slate-500">
    <i class="fa-solid fa-circle-notch fa-spin text-2xl mb-3"></i>
    <div>Loading your portal…</div>
  </div>

  <div v-else>
    <PageHeader eyebrow="Family" :title="portalTitle" :subtitle="termLabel">
      <button class="ui-btn ui-btn-ghost" :disabled="refreshing" @click="load"><i class="fa-solid fa-rotate" :class="{ 'fa-spin': refreshing }"></i> Refresh</button>
    </PageHeader>

    <div v-if="error" class="ui-alert ui-alert-danger">{{ error }}</div>

    <div v-else-if="!selected" class="ui-card empty-card">
      <i class="fa-solid fa-user-group"></i>
      <h2>No children linked yet</h2>
      <p>We could not match your sign-in email or phone number to a guardian record. Use the contact details the school has on file, or contact the school office.</p>
      <button class="ui-btn ui-btn-ghost" @click="load">Try again</button>
    </div>

    <div v-else class="portal">
      <div v-if="children.length > 1" class="child-bar">
        <button v-for="c in children" :key="c.id" type="button" class="child-pill" :class="{ on: c.id === selected.id }" @click="selectedId = c.id">
          <span class="child-avatar">{{ initials(c.full_name) }}</span>
          <span class="child-copy"><b>{{ c.full_name }}</b><small>{{ c.class_name }} · {{ c.admission_no }}</small></span>
        </button>
      </div>
      <div v-else class="child-single">
        <span class="child-avatar">{{ initials(selected.full_name) }}</span>
        <div><b>{{ selected.full_name }}</b><small>{{ selected.class_name }} · {{ selected.admission_no }}</small></div>
      </div>

      <div class="two-col">
        <section class="ui-card panel">
          <h2 class="panel-title">Results</h2>
          <div v-if="selected.results.length" class="table-wrap">
            <table class="portal-table">
              <thead><tr><th>Subject</th><th>Exam</th><th class="r">Score</th><th class="r">%</th><th>Grade</th><th></th></tr></thead>
              <tbody>
                <tr v-for="r in selected.results" :key="r.id">
                  <td><b>{{ r.subject }}</b><small>{{ fmtDate(r.date) }}</small></td>
                  <td>{{ r.exam }}</td>
                  <td class="r">{{ r.absent ? 'Absent' : `${r.raw_score}/${r.total_marks}` }}</td>
                  <td class="r">{{ r.percentage != null ? r.percentage + '%' : '—' }}</td>
                  <td>{{ r.grade || '—' }}</td>
                  <td class="r"><ExportMenu small label="Report card" :formats="['pdf', 'docx', 'print']" :busy="pdfBusy === `result-${r.id}`" :disabled="!!pdfBusy && pdfBusy !== `result-${r.id}`" @pick="f => downloadReportCard(r, f)" /></td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-else class="empty-line">Results will appear here once exams are published.</p>
        </section>

        <section class="ui-card panel">
          <h2 class="panel-title">Attendance</h2>
          <ul v-if="selected.attendance.recent.length" class="simple-list">
            <li v-for="(a, i) in selected.attendance.recent" :key="i">
              <span>{{ fmtDate(a.date) }}<small v-if="a.reason"> · {{ a.reason }}</small></span>
              <b class="att-status" :class="a.status">{{ a.status_display }}</b>
            </li>
          </ul>
          <p v-else class="empty-line">No attendance records yet.</p>
        </section>
      </div>

      <div class="two-col">
        <section class="ui-card panel">
          <h2 class="panel-title">Fees & payments</h2>
          <ul v-if="selected.fees.invoices.length" class="simple-list">
            <li v-for="inv in selected.fees.invoices" :key="inv.id">
              <span>{{ inv.number }}<small> · {{ inv.term }} · due {{ fmtDate(inv.due_date) }}</small></span>
              <span class="inv-actions">
                <span class="right"><b>{{ ghs(inv.balance) }}</b><small>{{ inv.status_display }}</small></span>
                <ExportMenu small label="Receipt" :formats="['pdf', 'docx', 'print']" :busy="pdfBusy === `inv-${inv.id}`" :disabled="!!pdfBusy && pdfBusy !== `inv-${inv.id}`" @pick="f => downloadReceipt(inv, f)" />
                <button v-if="Number(inv.balance) > 0" class="ui-btn ui-btn-green xs" @click="openPay(inv)"><i class="fa-solid fa-mobile-screen-button"></i> Pay</button>
              </span>
            </li>
          </ul>
          <p v-else class="empty-line">No invoices have been issued yet.</p>
          <template v-if="selected.fees.payments.length">
            <h3 class="sub-title">Recent payments</h3>
            <ul class="simple-list">
              <li v-for="p in selected.fees.payments" :key="p.id">
                <span>{{ p.method }}<small> · {{ p.invoice }} · {{ fmtDateTime(p.paid_at) }}</small></span>
                <b>{{ ghs(p.amount) }}</b>
              </li>
            </ul>
          </template>
        </section>

        <section class="ui-card panel">
          <h2 class="panel-title">Homework</h2>
          <ul v-if="selected.homework.length" class="simple-list">
            <li v-for="h in selected.homework" :key="h.id">
              <span>{{ h.title }}<small> · {{ h.subject }} · due {{ fmtDate(h.due_date) }}<template v-if="h.assignment_attachment"> · <a :href="h.assignment_attachment" target="_blank" rel="noopener">resource</a></template></small></span>
              <span class="right">
                <span><b>{{ h.status_display }}</b><small v-if="h.marks_awarded != null"> · {{ h.marks_awarded }}/{{ h.total_marks }}</small></span>
                <button v-if="['pending','late','missing'].includes(h.status)" class="ui-btn ui-btn-ghost xs" @click="openHw(h)"><i class="fa-solid fa-upload"></i> Submit</button>
              </span>
            </li>
          </ul>
          <p v-else class="empty-line">No homework has been published yet.</p>
        </section>
      </div>

      <section v-if="selected.quizzes?.length" class="ui-card panel">
        <h2 class="panel-title">Online quizzes</h2>
        <ul class="simple-list">
          <li v-for="qz in selected.quizzes" :key="qz.id">
            <span>{{ qz.title }}<small> · {{ qz.subject }} · {{ qz.question_count }} questions · {{ qz.duration_minutes }} min</small></span>
            <span class="right">
              <b v-if="qz.attempted">Score {{ qz.score }}/{{ qz.max_score }}</b>
              <button v-else class="ui-btn ui-btn-primary xs" :disabled="quizBusy" @click="openQuiz(qz)">Start quiz</button>
            </span>
          </li>
        </ul>
      </section>

      <section v-if="selected.announcements.length" class="ui-card panel">
        <h2 class="panel-title">School announcements</h2>
        <ul class="simple-list">
          <li v-for="a in selected.announcements" :key="a.id">
            <span>{{ a.title }}</span>
            <b class="date">{{ a.published_at ? fmtDate(a.published_at) : '' }}</b>
          </li>
        </ul>
      </section>
    </div>
  </div>

  <SidePanel :open="payOpen" title="Pay fees with MoMo" :subtitle="payTarget ? `${payTarget.number} · ${ghs(payTarget.balance)} outstanding` : ''" @close="payOpen = false">
    <div class="side-form">
      <div class="ui-field"><label class="ui-label">Mobile money number</label><input class="ui-input" v-model="payForm.phone" type="tel" inputmode="tel" placeholder="024 123 4567" /></div>
      <div class="ui-field"><label class="ui-label">Provider</label><div class="ui-select-wrap"><select class="ui-select" v-model="payForm.provider"><option value="mtn">MTN Mobile Money</option><option value="vodafone">Vodafone Cash</option><option value="airteltigo">AirtelTigo Money</option></select></div></div>
      <p class="ui-hint">You will receive a prompt on your phone to approve the payment. The invoice updates automatically once Hubtel confirms it.</p>
    </div>
    <template #footer>
      <button class="ui-btn ui-btn-ghost" @click="payOpen = false">Cancel</button>
      <button class="ui-btn ui-btn-green" :disabled="payBusy" @click="submitPay"><span v-if="payBusy" class="ui-spin"></span><template v-else><i class="fa-solid fa-paper-plane"></i> Send payment prompt</template></button>
    </template>
  </SidePanel>

  <SidePanel :open="hwOpen" title="Submit homework" :subtitle="hwTarget?.title || ''" @close="hwOpen = false">
    <div class="side-form">
      <div class="ui-field"><label class="ui-label">Written answer</label><textarea class="ui-textarea" rows="5" v-model="hwText" placeholder="Type your answer here…"></textarea></div>
      <div class="ui-field"><label class="ui-label">Attachment <span class="ui-opt">optional</span></label><input class="ui-input" type="file" @change="onHwFile" /></div>
      <p class="ui-hint">Due {{ hwTarget ? fmtDate(hwTarget.due_date) : '' }}. Late submissions are marked as late.</p>
    </div>
    <template #footer>
      <button class="ui-btn ui-btn-ghost" @click="hwOpen = false">Cancel</button>
      <button class="ui-btn ui-btn-primary" :disabled="hwBusy" @click="submitHw"><span v-if="hwBusy" class="ui-spin"></span><template v-else><i class="fa-solid fa-upload"></i> Submit homework</template></button>
    </template>
  </SidePanel>

  <SidePanel :open="quizOpen" :title="quiz?.title || 'Online quiz'" :subtitle="quiz ? `${quiz.subject} · ${quiz.questions.length} questions · max ${quiz.max_score}` : ''" wide @close="quizOpen = false">
    <div v-if="quiz" class="quiz-box">
      <p v-if="quiz.instructions" class="ui-hint">{{ quiz.instructions }}</p>
      <div v-for="(q, qi) in quiz.questions" :key="qi" class="quiz-q">
        <b>{{ qi + 1 }}. {{ q.question }} <small>({{ q.marks }} mark{{ q.marks === 1 ? '' : 's' }})</small></b>
        <label v-for="(opt, oi) in q.options" :key="oi" class="quiz-opt" :class="{ on: quizAnswers[qi] === oi }">
          <input type="radio" :name="`q-${qi}`" :value="oi" v-model.number="quizAnswers[qi]" /> {{ opt }}
        </label>
      </div>
    </div>
    <template #footer>
      <button class="ui-btn ui-btn-ghost" @click="quizOpen = false">Cancel</button>
      <button class="ui-btn ui-btn-primary" :disabled="quizBusy" @click="submitQuiz"><span v-if="quizBusy" class="ui-spin"></span><template v-else>Submit quiz</template></button>
    </template>
  </SidePanel>
</template>

<style scoped>
.portal { display:flex; flex-direction:column; gap:16px; }
.child-bar { display:flex; gap:8px; flex-wrap:wrap; }
.child-pill { display:inline-flex; align-items:center; gap:9px; padding:7px 12px; border-radius:12px; border:1.5px solid var(--nis-line); background:#fff; cursor:pointer; font:inherit; text-align:left; }
.child-pill:hover { border-color:var(--nis-line-2); }
.child-pill.on { border-color:var(--nis-brand); background:var(--nis-brand-soft); }
.child-single { display:flex; align-items:center; gap:10px; }
.child-single b { font-size:15px; color:var(--nis-navy); display:block; }
.child-single small { font-size:12px; color:var(--nis-muted); }
.child-avatar { width:34px; height:34px; border-radius:50%; display:grid; place-items:center; background:var(--nis-brand-soft); color:var(--nis-brand); font-weight:800; font-size:12px; flex-shrink:0; }
.child-copy { display:flex; flex-direction:column; min-width:0; }
.child-copy b { font-size:13px; color:var(--nis-ink); white-space:nowrap; }
.child-copy small { font-size:11px; color:var(--nis-muted); white-space:nowrap; }
.two-col { display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:16px; }
@media (max-width:850px){ .two-col { grid-template-columns:1fr; } }
.panel { padding:16px 18px; min-width:0; }
.panel-title { font-family:var(--nis-font-display); font-size:17px; font-weight:800; color:var(--nis-navy); margin-bottom:10px; }
.sub-title { font-family:var(--nis-font-display); font-size:14px; font-weight:800; color:var(--nis-navy); margin:14px 0 6px; }
.table-wrap { overflow-x:auto; }
.portal-table { width:100%; border-collapse:collapse; font-size:13px; }
.portal-table th { text-align:left; font-size:10px; font-weight:800; text-transform:uppercase; letter-spacing:.5px; color:var(--nis-muted); padding:6px 6px; border-bottom:1px solid var(--nis-line); white-space:nowrap; }
.portal-table td { padding:8px 6px; border-bottom:1px solid var(--nis-line); vertical-align:middle; }
.portal-table tr:last-child td { border-bottom:0; }
.portal-table td small { display:block; font-size:11px; color:var(--nis-muted); }
.portal-table .r { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
.simple-list { list-style:none; display:flex; flex-direction:column; }
.simple-list li { display:flex; justify-content:space-between; align-items:baseline; gap:12px; padding:8px 0; border-bottom:1px solid var(--nis-line); font-size:13px; color:var(--nis-ink-2); }
.simple-list li:last-child { border-bottom:0; }
.simple-list li > span:first-child { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.simple-list li small { color:var(--nis-muted); font-size:11px; }
.simple-list li b { font-variant-numeric:tabular-nums; white-space:nowrap; color:var(--nis-ink); }
.right { display:flex; flex-direction:column; align-items:flex-end; gap:1px; }
.right small { font-size:11px; color:var(--nis-muted); }
.att-status.P { color:var(--nis-green); }
.att-status.L { color:var(--nis-warning); }
.att-status.A { color:var(--nis-danger); }
.att-status.E { color:var(--nis-brand); }
.date { font-weight:500 !important; color:var(--nis-muted) !important; font-size:12px; }
.empty-line { font-size:12.5px; color:var(--nis-muted); padding:6px 0 2px; }
.empty-card { display:flex; flex-direction:column; align-items:center; text-align:center; gap:8px; padding:42px 24px; }
.empty-card i { font-size:28px; color:var(--nis-line-2); }
.empty-card h2 { font-family:var(--nis-font-display); font-size:20px; color:var(--nis-navy); font-weight:800; }
.empty-card p { font-size:13.5px; color:var(--nis-muted); max-width:460px; line-height:1.5; }
.inv-actions { display:flex; align-items:center; gap:6px; flex-shrink:0; }
.mini-btn { width:28px; height:28px; border-radius:8px; border:1px solid var(--nis-line); background:#fff; color:var(--nis-muted); cursor:pointer; font-size:11px; display:grid; place-items:center; }
.mini-btn:hover { color:var(--nis-navy); border-color:var(--nis-line-2); }
.ui-btn.xs { height:30px; padding:0 9px; font-size:11.5px; border-radius:8px; }
.side-form { display:flex; flex-direction:column; gap:14px; }
.quiz-box { display:flex; flex-direction:column; gap:14px; }
.quiz-q { border:1px solid var(--nis-line); border-radius:12px; padding:12px 14px; display:flex; flex-direction:column; gap:7px; }
.quiz-q b { font-size:13.5px; color:var(--nis-navy); } .quiz-q b small { color:var(--nis-muted); font-weight:500; }
.quiz-opt { display:flex; align-items:center; gap:9px; padding:8px 10px; border:1px solid var(--nis-line); border-radius:9px; font-size:13px; cursor:pointer; }
.quiz-opt:hover, .quiz-opt.on { border-color:var(--nis-brand); background:var(--nis-brand-soft); color:var(--nis-brand); }

</style>
