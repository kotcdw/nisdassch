<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '@/lib/api'
import { useToast, errMsg } from '@/lib/toast'

const props = defineProps<{ startClass?: string }>()
const emit = defineEmits<{ (e: 'changed'): void; (e: 'open', id: number): void }>()
const toast = useToast()

const sum = ref<any>(null); const sumLoading = ref(true)
const cls = ref(props.startClass || '')
const ro = ref<any>(null); const busy = ref(false); const to = ref(''); const note = ref('')
const decisions = reactive<Record<string, string>>({}); const result = ref<any>(null)

async function loadSummary() {
  sumLoading.value = true
  try { sum.value = (await api.get('/students/rollover/', { params: { summary: 1 } })).data }
  catch (e) { toast.error(errMsg(e)) } finally { sumLoading.value = false }
}
async function pick(id: string) { cls.value = id; result.value = null; note.value = ''; await load() }
async function load() {
  ro.value = null
  for (const k of Object.keys(decisions)) delete decisions[k]
  if (!cls.value) return
  busy.value = true
  try {
    const { data } = await api.get('/students/rollover/', { params: { class: cls.value } })
    ro.value = data; to.value = data.next_class ? String(data.next_class.id) : ''
    for (const p of data.students) decisions[p.id] = p.already_done ? '' : p.suggested
  } catch (e) { toast.error(errMsg(e)) } finally { busy.value = false }
}
onMounted(async () => { await loadSummary(); if (cls.value) await load() })

const counts = computed(() => {
  const c: Record<string, number> = { promote: 0, repeat: 0, graduate: 0, withdraw: 0 }
  for (const v of Object.values(decisions)) if (v) c[v] = (c[v] || 0) + 1
  return c
})
const pending = computed(() => (ro.value?.students || []).filter((p: any) => !p.already_done).length)
const fromReport = computed(() => (ro.value?.students || []).filter((p: any) => p.report_decision !== 'none').length)
function setAll(v: string) { if (!ro.value) return; for (const p of ro.value.students) if (!p.already_done) decisions[p.id] = v }

const status = (c: any) => !c.on_roll && !c.done ? 'empty' : c.done && c.done >= c.on_roll ? 'done' : c.done ? 'part' : 'todo'
const totals = computed(() => {
  const list = sum.value?.classes || []
  return { classes: list.length, done: list.filter((c: any) => status(c) === 'done' || (c.done && status(c) !== 'todo')).length, todo: list.filter((c: any) => status(c) === 'todo').length }
})
const nextTodo = computed(() => (sum.value?.classes || []).find((c: any) => String(c.id) !== cls.value && status(c) === 'todo'))

async function apply() {
  if (!ro.value || busy.value) return
  const body: Record<string, string> = {}
  for (const [k, v] of Object.entries(decisions)) if (v) body[k] = v
  if (!Object.keys(body).length) return toast.error('Nothing to do: every pupil is already done or left blank.')
  const c = counts.value
  if (c.promote && !to.value) return toast.error('Choose the class the promoted pupils move to.')
  const toName = ro.value.classes.find((x: any) => String(x.id) === to.value)?.name || ''
  const msg = `Roll over ${ro.value.school_class.name} for ${ro.value.academic_year?.name || 'this year'}?\n\n` +
    `${c.promote} promoted${c.promote ? ` to ${toName}` : ''}, ${c.repeat} repeating, ${c.graduate} graduating, ${c.withdraw} withdrawn.\n\n` +
    'Each pupil gets a line in their class history. Graduated and withdrawn pupils leave the roll; their records are kept.'
  if (!window.confirm(msg)) return
  busy.value = true
  try {
    const { data } = await api.post('/students/rollover/', { school_class: Number(cls.value), to_class: to.value ? Number(to.value) : null, decisions: body, note: note.value })
    toast.success(`Done: ${data.counts.promote} promoted, ${data.counts.repeat} repeating, ${data.counts.graduate} graduated, ${data.counts.withdraw} withdrawn.`)
    emit('changed'); await Promise.all([loadSummary(), load()]); result.value = data
  } catch (e) { toast.error(errMsg(e, 'The rollover could not be done.')) } finally { busy.value = false }
}
</script>

<template>
  <div class="ro">
    <div class="cols">
      <aside class="ui-card blk">
        <h3 class="h">Classes · {{ sum?.academic_year?.name || 'year not set' }}</h3>
        <div v-if="sumLoading && !sum" class="ui-hint">Loading…</div>
        <p v-else class="sub">{{ totals.todo }} of {{ totals.classes }} classes still to do</p>
        <button v-for="c in sum?.classes || []" :key="c.id" class="cl" :class="['s-' + status(c), { on: cls === String(c.id) }]" @click="pick(String(c.id))">
          <span class="n">{{ c.name }}<small>{{ c.on_roll }} on roll<template v-if="c.next_class"> · next: {{ c.next_class }}</template><template v-else> · top class</template></small></span>
          <span class="st">
            <span v-if="status(c) === 'done'" class="ui-badge ui-badge-green">Done</span>
            <span v-else-if="status(c) === 'part'" class="ui-badge ui-badge-amber">{{ c.done }} done</span>
            <span v-else-if="status(c) === 'empty'" class="ui-badge ui-badge-grey">Empty</span>
            <span v-else class="ui-badge ui-badge-navy">To do</span>
          </span>
        </button>
      </aside>

      <section class="ui-card blk main">
        <div v-if="!cls" class="none"><i class="fa-solid fa-arrow-up-wide-short"></i><p>Choose a class on the left to see its pupils.</p></div>
        <div v-else-if="busy && !ro" class="ui-hint">Loading…</div>
        <template v-else-if="ro">
          <div class="top">
            <div><h3 class="h">{{ ro.school_class.name }}</h3><p class="sub">{{ ro.students.length }} on roll · {{ pending }} to decide · {{ fromReport }} with a report-card decision</p></div>
            <div class="ui-field to"><label class="ui-label">Promoted pupils move to</label><div class="ui-select-wrap"><select class="ui-select" v-model="to"><option value="">{{ ro.is_top_class ? 'Top class: graduate them instead' : 'Select' }}</option><option v-for="c in ro.classes" :key="c.id" :value="String(c.id)" :disabled="String(c.id) === cls">{{ c.name }}</option></select></div></div>
          </div>
          <div v-if="result" class="ui-alert ui-alert-success">
<span>            Done: {{ result.counts.promote }} promoted, {{ result.counts.repeat }} repeating, {{ result.counts.graduate }} graduated, {{ result.counts.withdraw }} withdrawn.
            <template v-if="result.skipped?.length"> Skipped (already done this year): {{ result.skipped.join(', ') }}.</template>
            <button v-if="nextTodo" class="ui-btn-link" @click="pick(String(nextTodo.id))">Next class to do: {{ nextTodo.name }} →</button></span>
          </div>
          <div class="setall" v-if="pending">
            <span class="sub">Set everyone still to decide to:</span>
            <button class="ui-btn ui-btn-ghost sm" @click="setAll('promote')">Promote</button>
            <button class="ui-btn ui-btn-ghost sm" @click="setAll('repeat')">Repeat</button>
            <button class="ui-btn ui-btn-ghost sm" @click="setAll('graduate')">Graduate</button>
            <button class="ui-btn ui-btn-ghost sm" @click="setAll('')">Leave for now</button>
          </div>
          <table class="tb">
            <thead><tr><th>Pupil</th><th>Report card says</th><th>Decision</th></tr></thead>
            <tbody>
              <tr v-for="p in ro.students" :key="p.id" :class="{ dim: p.already_done }">
                <td><button class="ui-btn-link nm" @click="emit('open', p.id)">{{ p.full_name }}</button><small>{{ p.admission_no }}</small></td>
                <td><span class="sub">{{ p.report_decision === 'none' ? '—' : p.report_decision }}</span></td>
                <td>
                  <span v-if="p.already_done" class="ui-badge ui-badge-grey">Done this year</span>
                  <div v-else class="seg">
                    <button v-for="d in [['promote','Promote'],['repeat','Repeat'],['graduate','Graduate'],['withdraw','Withdraw'],['','Later']]" :key="d[0]"
                      :class="[d[0] || 'later', { on: decisions[p.id] === d[0] }]" @click="decisions[p.id] = d[0]">{{ d[1] }}</button>
                  </div>
                </td>
              </tr>
              <tr v-if="!ro.students.length"><td colspan="3" class="ui-hint">No pupils on roll in this class.</td></tr>
            </tbody>
          </table>
          <div class="ui-field mt"><label class="ui-label">Note <span class="ui-opt">optional, saved in each pupil's history</span></label><input class="ui-input" v-model="note" placeholder="e.g. Promotion after third-term results" /></div>
          <div class="bar">
            <span class="tally"><b>{{ counts.promote }}</b> promote · <b>{{ counts.repeat }}</b> repeat · <b>{{ counts.graduate }}</b> graduate · <b>{{ counts.withdraw }}</b> withdraw</span>
            <button class="ui-btn ui-btn-primary" :disabled="busy || !pending" @click="apply"><span v-if="busy" class="ui-spin"></span><template v-else><i class="fa-solid fa-check"></i> Apply rollover</template></button>
          </div>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.ro { max-width:1150px; }
.intro { font-size:13px; margin-bottom:16px; }
.cols { display:grid; grid-template-columns:300px 1fr; gap:16px; align-items:start; }
.blk { padding:18px 20px; }
.h { font-size:15px; font-weight:800; color:var(--nis-navy); margin:0 0 4px; }
.sub { color:var(--nis-muted); font-size:12.5px; margin:0 0 10px; }
.cl { width:100%; display:flex; align-items:center; gap:10px; text-align:left; border:1px solid var(--nis-line); background:#fff; border-radius:10px; padding:9px 12px; margin-bottom:6px; cursor:pointer; }
.cl .n { flex:1; font-weight:700; color:var(--nis-navy); font-size:13.5px; } .cl small { display:block; font-weight:400; color:var(--nis-muted); font-size:11.5px; }
.cl.on { border-color:var(--nis-navy); box-shadow:0 0 0 1px var(--nis-navy) inset; background:var(--nis-brand-soft); }
.cl.s-done, .cl.s-empty { opacity:.75; }
.none { text-align:center; padding:50px 10px; color:var(--nis-muted); } .none i { font-size:28px; color:var(--nis-royal); }
.top { display:flex; justify-content:space-between; gap:16px; align-items:flex-end; flex-wrap:wrap; margin-bottom:12px; }
.to { min-width:260px; margin:0; }
.setall { display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin:6px 0 10px; } .setall .sub { margin:0; }
.ui-btn.sm { height:30px; padding:0 12px; font-size:12.5px; }
.tb { width:100%; border-collapse:collapse; font-size:13px; }
.tb th { text-align:left; font-size:10.5px; text-transform:uppercase; letter-spacing:.5px; color:var(--nis-muted); padding:8px; border-bottom:1px solid var(--nis-line); }
.tb td { padding:8px; border-bottom:1px solid var(--nis-line); vertical-align:middle; }
.tb td small { display:block; color:var(--nis-muted); font-size:11px; }
.tb tr.dim td { opacity:.6; }
.nm { font-weight:600; margin:0; }
.seg { display:inline-flex; border:1px solid var(--nis-line); border-radius:9px; overflow:hidden; flex-wrap:wrap; }
.seg button { border:0; border-right:1px solid var(--nis-line); background:#fff; padding:5px 10px; font-size:12px; cursor:pointer; color:var(--nis-ink-2); }
.seg button:last-child { border-right:0; }
.seg button.on.promote { background:#e7f6ee; color:#1f7a4d; font-weight:700; }
.seg button.on.repeat { background:#fff4e0; color:#92400e; font-weight:700; }
.seg button.on.graduate { background:var(--nis-brand-soft); color:var(--nis-navy); font-weight:700; }
.seg button.on.withdraw { background:#fde8e8; color:#b42318; font-weight:700; }
.seg button.on.later { background:var(--nis-surface-2, #eef2f8); font-weight:700; }
.mt { margin-top:14px; }
.bar { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:14px; flex-wrap:wrap; }
.tally { font-size:13px; color:var(--nis-muted); } .tally b { color:var(--nis-navy); }
.ui-alert-success .ui-btn-link { margin-left:8px; }
@media (max-width: 900px) { .cols { grid-template-columns:1fr; } }
</style>
