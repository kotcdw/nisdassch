<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '@/lib/api'
import { rows } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/components/app/PageHeader.vue'
import SidePanel from '@/components/app/SidePanel.vue'

const toast = useToast()
const auth = useAuthStore()
const isAdmin = computed(() => !!auth.user && (auth.user.is_super_admin === true || ['superadmin', 'head', 'admin'].includes(auth.user.role)))
const classes = ref<any[]>([]); const periods = ref<any[]>([]); const subjects = ref<any[]>([]); const teachers = ref<any[]>([]); const lessons = ref<any[]>([])
const cls = ref(''); const teacherSel = ref(''); const mode = ref<'class' | 'teacher'>('class')
const loading = ref(true); const loadError = ref('')
const clashes = ref<any>({ clashes: [], overloads: [] }); const showClashes = ref(false)
const DAYS = [{ n: 1, l: 'Monday' }, { n: 2, l: 'Tuesday' }, { n: 3, l: 'Wednesday' }, { n: 4, l: 'Thursday' }, { n: 5, l: 'Friday' }]

async function loadClashes() { try { clashes.value = (await api.get('/timetable/clashes/')).data } catch { /* optional */ } }
async function load() {
  try {
    const [c, p, s, l] = await Promise.all([api.get('/classes/?page_size=200'), api.get('/periods/'), api.get('/subjects/?page_size=200'), api.get('/lessons/?page_size=1000')])
    classes.value = rows(c.data); periods.value = rows(p.data); subjects.value = rows(s.data); lessons.value = rows(l.data)
    // Only administrators may list staff accounts. Everyone else gets the teachers named on the
    // timetable itself (and always themselves), so a teacher can still open "By teacher".
    if (isAdmin.value) {
      try { teachers.value = rows((await api.get('/users/?page_size=300')).data).filter((u: any) => ['teacher', 'head', 'admin'].includes(u.role)) } catch { teachers.value = [] }
    } else {
      const seen = new Map<number, any>()
      if (auth.user?.id) seen.set(auth.user.id, { id: auth.user.id, full_name: auth.user.full_name || 'Me', role: auth.user.role })
      for (const l of lessons.value) if (l.teacher && !seen.has(l.teacher)) seen.set(l.teacher, { id: l.teacher, full_name: l.teacher_name || 'Teacher', role: 'teacher' })
      teachers.value = [...seen.values()].sort((a, b) => String(a.full_name).localeCompare(String(b.full_name)))
    }
    if (!cls.value) cls.value = String(classes.value[0]?.id || '')
    if (!teacherSel.value) teacherSel.value = String((teachers.value.find(t => t.id === auth.user?.id) || teachers.value[0])?.id || '')
  } catch (e: any) { loadError.value = e?.response?.status === 403 ? 'The timetable is only available to staff accounts.' : errMsg(e) } finally { loading.value = false }
  loadClashes()
}
onMounted(load)
const shown = computed(() => mode.value === 'class'
  ? lessons.value.filter(l => String(l.school_class) === cls.value)
  : lessons.value.filter(l => String(l.teacher) === teacherSel.value))
const cell = (day: number, period: number) => shown.value.find(l => l.day === day && l.period === period)
const fmtT = (t: string) => t?.slice(0, 5)
const teacherOf = (l: any) => l.teacher_name ? l.teacher_name.split(' ').slice(-1)[0] : ''
const teachingSlots = computed(() => DAYS.length * periods.value.filter(p => !p.is_break).length)
const issueCount = computed(() => (clashes.value.clashes?.length || 0) + (clashes.value.overloads?.length || 0))
const dayName = (n: number) => DAYS.find(d => d.n === n)?.l
const periodName = (id: number) => periods.value.find(p => p.id === id)?.name
const className = (id: number | string) => classes.value.find(c => String(c.id) === String(id))?.name || ''

/* edit one lesson */
const panel = ref(false); const saving = ref(false)
const edit = reactive({ id: 0, day: 1, period: 0, subject: '', teacher: '', room: '' })
function open(day: number, period: any) {
  if (mode.value !== 'class' || !isAdmin.value) return
  const l = cell(day, period.id)
  Object.assign(edit, { id: l?.id || 0, day, period: period.id, subject: l?.subject || '', teacher: l?.teacher || '', room: l?.room || '' }); panel.value = true
}
async function save() {
  if (!edit.subject) return toast.error('Choose a subject.')
  saving.value = true
  try {
    const body = { school_class: cls.value, day: edit.day, period: edit.period, subject: edit.subject, teacher: edit.teacher || null, room: edit.room }
    if (edit.id) await api.patch(`/lessons/${edit.id}/`, body); else await api.post('/lessons/', body)
    toast.success('Lesson saved'); panel.value = false; await load()
  } catch (e) { toast.error(errMsg(e)) } finally { saving.value = false }
}
async function remove() { if (!edit.id) return; try { await api.delete(`/lessons/${edit.id}/`); toast.success('Lesson removed'); panel.value = false; await load() } catch (e) { toast.error(errMsg(e)) } }

/* subject loads: periods a week per subject for the class */
const loadsPanel = ref(false); const loads = ref<any[]>([]); const loadsBusy = ref(false)
const newLoad = reactive({ subject: '', teacher: '', periods_per_week: 4, max_per_day: 2, room: '' })
async function fetchLoads() { try { loads.value = rows((await api.get('/subject-loads/', { params: { class: cls.value } })).data) } catch (e) { toast.error(errMsg(e)) } }
async function openLoads() { await fetchLoads(); loadsPanel.value = true }
const loadTotal = computed(() => loads.value.reduce((n, l) => n + (Number(l.periods_per_week) || 0), 0))
async function addLoad() {
  if (!newLoad.subject) return toast.error('Choose a subject.')
  loadsBusy.value = true
  try {
    await api.post('/subject-loads/', { ...newLoad, school_class: cls.value, teacher: newLoad.teacher || null })
    Object.assign(newLoad, { subject: '', teacher: '', periods_per_week: 4, max_per_day: 2, room: '' }); await fetchLoads()
  } catch (e) { toast.error(errMsg(e)) } finally { loadsBusy.value = false }
}
async function saveLoad(l: any) {
  try { await api.patch(`/subject-loads/${l.id}/`, { teacher: l.teacher || null, periods_per_week: Number(l.periods_per_week), max_per_day: Number(l.max_per_day), room: l.room || '' }) } catch (e) { toast.error(errMsg(e)); await fetchLoads() }
}
async function removeLoad(l: any) { try { await api.delete(`/subject-loads/${l.id}/`); await fetchLoads() } catch (e) { toast.error(errMsg(e)) } }
async function copyLoadsFrom(fromId: string) {
  if (!fromId) return
  loadsBusy.value = true
  try {
    const src = rows((await api.get('/subject-loads/', { params: { class: fromId } })).data)
    const have = new Set(loads.value.map(l => l.subject))
    let n = 0
    for (const l of src) { if (have.has(l.subject)) continue; await api.post('/subject-loads/', { school_class: cls.value, subject: l.subject, teacher: null, periods_per_week: l.periods_per_week, max_per_day: l.max_per_day, room: '' }); n++ }
    toast.success(n ? `Copied ${n} subject(s). Choose the teachers for this class.` : 'Nothing new to copy.'); await fetchLoads()
  } catch (e) { toast.error(errMsg(e)) } finally { loadsBusy.value = false }
}
function onCopyPick(e: Event) { const el = e.target as HTMLSelectElement; const v = el.value; el.value = ''; copyLoadsFrom(v) }

/* generator */
const genPanel = ref(false); const genBusy = ref(false); const preview = ref<any>(null)
const gen = reactive({ scope: 'class' as 'class' | 'all', replace: true })
function openGenerate() { preview.value = null; genPanel.value = true }
function genBody(apply: boolean) { return { classes: gen.scope === 'all' ? 'all' : [Number(cls.value)], replace: gen.replace, apply } }
async function runPreview() {
  genBusy.value = true
  try { preview.value = (await api.post('/timetable/generate/', genBody(false))).data } catch (e) { toast.error(errMsg(e)) } finally { genBusy.value = false }
}
async function applyGenerated() {
  genBusy.value = true
  try {
    const { data } = await api.post('/timetable/generate/', genBody(true))
    toast.success(`Timetable saved: ${data.placed.length} lessons${data.unplaced.length ? `, ${data.unplaced.length} could not be placed` : ''}.`)
    genPanel.value = false; preview.value = null; await load()
  } catch (e) { toast.error(errMsg(e)) } finally { genBusy.value = false }
}
const previewClassCount = computed(() => new Set((preview.value?.placed || []).map((p: any) => p.school_class)).size)
watch(() => [gen.scope, gen.replace], () => { preview.value = null })

/* cover for an absent teacher */
const coverPanel = ref(false); const coverBusy = ref(false); const plan = ref<any>(null)
const cover = reactive({ teacher: '', date: new Date().toISOString().slice(0, 10), reason: '' })
const picks = reactive<Record<number, string>>({})
function openCover() { plan.value = null; cover.teacher = mode.value === 'teacher' ? teacherSel.value : ''; coverPanel.value = true }
async function loadPlan() {
  if (!cover.teacher || !cover.date) return toast.error('Choose the teacher and the date.')
  coverBusy.value = true
  try {
    plan.value = (await api.get('/timetable/cover/', { params: { teacher: cover.teacher, date: cover.date } })).data
    for (const r of plan.value.lessons) picks[r.lesson] = r.suggested ? String(r.suggested.id) : ''
  } catch (e) { toast.error(errMsg(e)) } finally { coverBusy.value = false }
}
async function saveCover() {
  if (!plan.value) return
  coverBusy.value = true
  let n = 0
  try {
    for (const r of plan.value.lessons) {
      const sub = picks[r.lesson]
      if (r.substitution) {
        if (sub) await api.patch(`/substitutions/${r.substitution}/`, { substitute: Number(sub), reason: cover.reason })
        else await api.delete(`/substitutions/${r.substitution}/`)
        n++
      } else if (sub) {
        await api.post('/substitutions/', { lesson: r.lesson, date: cover.date, substitute: Number(sub), reason: cover.reason })
        n++
      }
    }
    toast.success(n ? `Cover saved for ${n} lesson(s).` : 'Nothing to save.'); await loadPlan()
  } catch (e) { toast.error(errMsg(e)); await loadPlan() } finally { coverBusy.value = false }
}
const weekdayOf = (d: string) => { const n = new Date(d + 'T12:00:00').getDay(); return n === 0 ? 7 : n }
watch(() => [cover.date, cover.teacher], () => { plan.value = null })
watch(cls, () => { if (loadsPanel.value) fetchLoads() })
</script>

<template>
  <div>
    <PageHeader eyebrow="Academics" title="Timetable">
      <div class="seg" role="tablist"><button role="tab" :aria-selected="mode === 'class'" :class="{ on: mode === 'class' }" @click="mode = 'class'">By class</button><button role="tab" :aria-selected="mode === 'teacher'" :class="{ on: mode === 'teacher' }" @click="mode = 'teacher'">By teacher</button></div>
      <div v-if="mode === 'class'" class="ui-select-wrap pick" data-tour="tt.class"><select class="ui-select" v-model="cls" aria-label="Class"><option v-for="c in classes" :key="c.id" :value="String(c.id)">{{ c.name }}</option></select><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="m6 9 6 6 6-6"/></svg></div>
      <div v-else class="ui-select-wrap pick"><select class="ui-select" v-model="teacherSel" aria-label="Teacher"><option v-for="t in teachers" :key="t.id" :value="String(t.id)">{{ t.full_name }}</option></select><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="m6 9 6 6 6-6"/></svg></div>
    </PageHeader>

    <div v-if="!loading && !loadError && classes.length && periods.length" class="bar">
      <span class="stat"><b>{{ shown.length }}</b> of {{ teachingSlots }} periods filled</span>
      <button v-if="issueCount" class="clash-chip" @click="showClashes = !showClashes"><i class="fa-solid fa-triangle-exclamation"></i> {{ issueCount }} clash{{ issueCount === 1 ? '' : 'es' }} to fix</button>
      <span v-else class="ok-chip"><i class="fa-solid fa-circle-check"></i> No clashes</span>
      <span class="grow"></span>
      <template v-if="isAdmin">
        <button class="ui-btn ui-btn-ghost" @click="openCover"><i class="fa-solid fa-user-clock"></i> Arrange cover</button>
        <button v-if="mode === 'class'" class="ui-btn ui-btn-ghost" @click="openLoads"><i class="fa-solid fa-list-ol"></i> Subjects per week</button>
        <button class="ui-btn ui-btn-primary" @click="openGenerate"><i class="fa-solid fa-wand-magic-sparkles"></i> Generate</button>
      </template>
    </div>

    <div v-if="showClashes && issueCount" class="ui-card clash-list">
      <div v-for="(c, i) in clashes.clashes" :key="'c' + i" class="clash"><i class="fa-solid" :class="c.kind === 'teacher' ? 'fa-chalkboard-user' : 'fa-door-open'"></i>
        <span><b>{{ c.who }}</b> is booked twice on {{ dayName(c.day) }}, {{ c.period_name }}: {{ c.lessons.map((l: any) => `${l.class_name} (${l.subject_name})`).join(' and ') }}.</span></div>
      <div v-for="(o, i) in clashes.overloads" :key="'o' + i" class="clash"><i class="fa-solid fa-scale-unbalanced"></i>
        <span><b>{{ o.who }}</b> has {{ o.periods }} periods a week planned but the week has only {{ o.slots }}.</span></div>
    </div>

    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <div v-else-if="loading" class="ui-card loading"><i class="fa-solid fa-circle-notch fa-spin"></i> Loading timetable…</div>
    <div v-else-if="!classes.length" class="ui-card empty"><i class="fa-regular fa-folder-open"></i><p>No classes configured yet. Add classes under <RouterLink to="/settings">Settings</RouterLink> first.</p></div>
    <div v-else-if="!periods.length" class="ui-card empty"><i class="fa-regular fa-clock"></i><p>No periods defined yet. Add the school's periods under <RouterLink to="/settings">Settings</RouterLink> first.</p></div>
    <div v-else class="ui-card tt-wrap" data-tour="tt.grid">
      <table class="tt">
        <thead><tr><th class="ph">Period</th><th v-for="d in DAYS" :key="d.n">{{ d.l }}</th></tr></thead>
        <tbody>
          <tr v-for="p in periods" :key="p.id" :class="{ brk: p.is_break }">
            <td class="ph"><b>{{ p.name }}</b><small>{{ fmtT(p.start_time) }} – {{ fmtT(p.end_time) }}</small></td>
            <td v-if="p.is_break" :colspan="DAYS.length" class="brk-cell">{{ p.name }}</td>
            <template v-else>
              <td v-for="d in DAYS" :key="d.n" class="slot" :class="{ ro: mode !== 'class' || !isAdmin }" @click="open(d.n, p)">
                <div v-if="cell(d.n, p.id)" class="les" :style="{ '--c': cell(d.n, p.id).subject_color || '#1b2f86' }">
                  <b>{{ cell(d.n, p.id).subject_name }}</b>
                  <small v-if="mode === 'class'">{{ teacherOf(cell(d.n, p.id)) }}<span v-if="cell(d.n, p.id).room"> · {{ cell(d.n, p.id).room }}</span></small>
                  <small v-else>{{ cell(d.n, p.id).class_name }}<span v-if="cell(d.n, p.id).room"> · {{ cell(d.n, p.id).room }}</span></small>
                </div>
                <div v-else-if="mode === 'class' && isAdmin" class="free"><i class="fa-solid fa-plus"></i></div>
              </td>
            </template>
          </tr>
        </tbody>
      </table>
    </div>

    <SidePanel :open="panel" :title="edit.id ? 'Edit lesson' : 'Add lesson'" :subtitle="`${dayName(edit.day)} · ${periodName(edit.period)}`" @close="panel = false">
      <div class="ui-field"><label class="ui-label">Subject <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="edit.subject"><option value="">Select</option><option v-for="s in subjects" :key="s.id" :value="s.id">{{ s.name }}</option></select></div></div>
      <div class="ui-field mt"><label class="ui-label">Teacher</label><div class="ui-select-wrap"><select class="ui-select" v-model="edit.teacher"><option value="">Unassigned</option><option v-for="t in teachers" :key="t.id" :value="t.id">{{ t.full_name }}</option></select></div></div>
      <div class="ui-field mt"><label class="ui-label">Room <span class="ui-opt">optional</span></label><input class="ui-input" v-model="edit.room" placeholder="e.g. Block B · Room 3" /></div>
      <p class="ui-hint mt">The teacher, the class and the room are checked for clashes when you save.</p>
      <template #footer>
        <button v-if="edit.id" class="ui-btn ui-btn-ghost danger" @click="remove"><i class="fa-regular fa-trash-can"></i> Remove</button>
        <span class="grow"></span>
        <button class="ui-btn ui-btn-ghost" @click="panel = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" :disabled="saving" @click="save"><span v-if="saving" class="ui-spin"></span><template v-else>Save</template></button>
      </template>
    </SidePanel>

    <SidePanel :open="loadsPanel" title="Subjects per week" :subtitle="className(cls)" @close="loadsPanel = false">
      <p class="ui-hint">How many periods a week this class has of each subject, and who teaches it. The generator uses this. <b>{{ loadTotal }}</b> of {{ teachingSlots }} periods planned.</p>
      <div v-if="loadTotal > teachingSlots" class="ui-alert ui-alert-danger mt">More periods are planned than the week has.</div>
      <table v-if="loads.length" class="lt mt">
        <thead><tr><th>Subject</th><th>Teacher</th><th title="Periods a week">/wk</th><th title="Most on one day">/day</th><th></th></tr></thead>
        <tbody><tr v-for="l in loads" :key="l.id">
          <td><b>{{ l.subject_name }}</b></td>
          <td><select class="ui-select sm" v-model="l.teacher" @change="saveLoad(l)"><option :value="null">Unassigned</option><option v-for="t in teachers" :key="t.id" :value="t.id">{{ t.full_name }}</option></select></td>
          <td><input class="ui-input sm num" type="number" min="1" max="40" v-model.number="l.periods_per_week" @change="saveLoad(l)" /></td>
          <td><input class="ui-input sm num" type="number" min="1" max="10" v-model.number="l.max_per_day" @change="saveLoad(l)" /></td>
          <td><button class="ui-btn ui-btn-ghost xs" aria-label="Remove" @click="removeLoad(l)"><i class="fa-regular fa-trash-can"></i></button></td>
        </tr></tbody>
      </table>
      <p v-else class="ui-hint mt">No subjects planned for this class yet.</p>
      <h4 class="sub mt">Add a subject</h4>
      <div class="addgrid">
        <div class="ui-select-wrap"><select class="ui-select" v-model="newLoad.subject"><option value="">Subject</option><option v-for="s in subjects" :key="s.id" :value="s.id">{{ s.name }}</option></select></div>
        <div class="ui-select-wrap"><select class="ui-select" v-model="newLoad.teacher"><option value="">Teacher</option><option v-for="t in teachers" :key="t.id" :value="t.id">{{ t.full_name }}</option></select></div>
        <label class="mini">Periods a week<input class="ui-input" type="number" min="1" max="40" v-model.number="newLoad.periods_per_week" /></label>
        <label class="mini">Most on one day<input class="ui-input" type="number" min="1" max="10" v-model.number="newLoad.max_per_day" /></label>
        <input class="ui-input span2" v-model="newLoad.room" placeholder="Room (optional, e.g. Science Lab)" />
      </div>
      <button class="ui-btn ui-btn-primary mt" :disabled="loadsBusy" @click="addLoad"><i class="fa-solid fa-plus"></i> Add subject</button>
      <h4 class="sub mt">Copy from another class</h4>
      <div class="ui-select-wrap"><select class="ui-select" :disabled="loadsBusy" @change="onCopyPick"><option value="">Choose a class…</option><option v-for="c in classes.filter(c => String(c.id) !== cls)" :key="c.id" :value="String(c.id)">{{ c.name }}</option></select></div>
    </SidePanel>

    <SidePanel :open="genPanel" title="Generate the timetable" subtitle="Places each subject's periods with no teacher, class or room clashes" @close="genPanel = false">
      <div class="ui-field"><label class="ui-label">Which classes</label>
        <label class="radio"><input type="radio" value="class" v-model="gen.scope" /> {{ className(cls) }} only</label>
        <label class="radio"><input type="radio" value="all" v-model="gen.scope" /> Every class</label>
      </div>
      <div class="ui-field mt"><label class="ui-label">Lessons already in the grid</label>
        <label class="radio"><input type="radio" :value="true" v-model="gen.replace" /> Replace them with a fresh timetable</label>
        <label class="radio"><input type="radio" :value="false" v-model="gen.replace" /> Keep them and fill the gaps</label>
      </div>
      <p class="ui-hint mt">Other classes' lessons stay where they are, and their teachers and rooms count as busy.</p>
      <button class="ui-btn ui-btn-ghost mt" :disabled="genBusy" @click="runPreview"><span v-if="genBusy && !preview" class="ui-spin"></span><template v-else><i class="fa-solid fa-eye"></i> Preview</template></button>
      <div v-if="preview" class="pv mt">
        <p><b>{{ preview.placed.length }}</b> lessons can be placed<template v-if="previewClassCount > 1"> across {{ previewClassCount }} classes</template>.</p>
        <div v-if="preview.unplaced.length" class="ui-alert ui-alert-danger">
          <b>{{ preview.unplaced.length }} lesson(s) cannot be placed:</b>
          <ul><li v-for="(u, i) in preview.unplaced.slice(0, 12)" :key="i">{{ u.class_name }} · {{ u.subject_name }}<template v-if="u.teacher_name"> ({{ u.teacher_name }})</template>: {{ u.reason }}</li></ul>
          <small v-if="preview.unplaced.length > 12">and {{ preview.unplaced.length - 12 }} more.</small>
        </div>
        <p v-else-if="preview.placed.length" class="okline"><i class="fa-solid fa-circle-check"></i> Everything fits.</p>
        <p v-if="!preview.placed.length" class="ui-hint">Nothing to place. Set the subjects per week first.</p>
      </div>
      <template #footer>
        <span class="grow"></span>
        <button class="ui-btn ui-btn-ghost" @click="genPanel = false">Cancel</button>
        <button class="ui-btn ui-btn-primary" :disabled="genBusy || !preview || !preview.placed.length" @click="applyGenerated"><span v-if="genBusy && preview" class="ui-spin"></span><template v-else>Save this timetable</template></button>
      </template>
    </SidePanel>

    <SidePanel :open="coverPanel" title="Arrange cover" subtitle="A teacher is away: find free teachers for their lessons" @close="coverPanel = false">
      <div class="ui-field"><label class="ui-label">Teacher who is away</label><div class="ui-select-wrap"><select class="ui-select" v-model="cover.teacher"><option value="">Choose a teacher</option><option v-for="t in teachers" :key="t.id" :value="String(t.id)">{{ t.full_name }}</option></select></div></div>
      <div class="ui-field mt"><label class="ui-label">Date</label><input class="ui-input" type="date" v-model="cover.date" /></div>
      <p v-if="weekdayOf(cover.date) > 5" class="ui-hint">That date is a weekend.</p>
      <div class="ui-field mt"><label class="ui-label">Reason <span class="ui-opt">optional</span></label><input class="ui-input" v-model="cover.reason" placeholder="e.g. Sick leave, workshop" /></div>
      <button class="ui-btn ui-btn-ghost mt" :disabled="coverBusy" @click="loadPlan"><i class="fa-solid fa-magnifying-glass"></i> Find cover</button>
      <div v-if="plan" class="mt">
        <p v-if="!plan.lessons.length" class="ui-hint">This teacher has no lessons on {{ dayName(plan.day) || 'that day' }}.</p>
        <div v-for="r in plan.lessons" :key="r.lesson" class="cov">
          <div><b>{{ r.period_name }}</b> <small>{{ r.start_time }}</small><div class="ui-hint">{{ r.class_name }} · {{ r.subject_name }}</div></div>
          <div class="ui-select-wrap"><select class="ui-select sm" v-model="picks[r.lesson]" :aria-label="`Cover for ${r.period_name}`">
            <option value="">No cover</option>
            <option v-if="r.suggested && !r.free.some((f: any) => f.id === r.suggested.id)" :value="String(r.suggested.id)">{{ r.suggested.full_name }}</option>
            <option v-for="f in r.free" :key="f.id" :value="String(f.id)">{{ f.full_name }}</option>
          </select></div>
          <span v-if="r.substitution" class="saved" title="Saved"><i class="fa-solid fa-check"></i></span><span v-else></span>
        </div>
        <p v-if="plan.lessons.length" class="ui-hint mt">Suggestions favour teachers with the lightest week.</p>
      </div>
      <template #footer>
        <span class="grow"></span>
        <button class="ui-btn ui-btn-ghost" @click="coverPanel = false">Close</button>
        <button class="ui-btn ui-btn-primary" :disabled="coverBusy || !plan || !plan.lessons.length" @click="saveCover"><span v-if="coverBusy && plan" class="ui-spin"></span><template v-else>Save cover</template></button>
      </template>
    </SidePanel>
  </div>
</template>

<style scoped>
.pick { width:220px; } .pick .ui-select { height:40px; font-weight:700; color:var(--nis-navy); }
.seg { display:inline-flex; border:1px solid var(--nis-line); border-radius:11px; overflow:hidden; background:#fff; }
.seg button { border:0; background:transparent; padding:0 14px; height:38px; font:inherit; font-size:13px; font-weight:700; color:var(--nis-muted); cursor:pointer; }
.seg button.on { background:var(--nis-brand-soft); color:var(--nis-brand); }
.bar { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:12px; }
.stat { font-size:13px; color:var(--nis-muted); } .stat b { color:var(--nis-ink); }
.clash-chip { border:1px solid #fcd34d; background:#fffbeb; color:#92400e; font:inherit; font-size:12.5px; font-weight:700; border-radius:999px; padding:5px 12px; cursor:pointer; }
.ok-chip { font-size:12.5px; font-weight:700; color:#15803d; } .ok-chip i, .clash-chip i { margin-right:4px; }
.clash-list { padding:12px 16px; margin-bottom:12px; display:flex; flex-direction:column; gap:8px; }
.clash { display:flex; gap:10px; font-size:13.5px; color:var(--nis-ink-2); } .clash i { color:#d97706; margin-top:3px; width:16px; }
.loading { display:flex; align-items:center; justify-content:center; gap:10px; padding:48px 16px; color:var(--nis-muted); font-size:14px; }
.empty { padding:40px; text-align:center; color:var(--nis-muted); } .empty i { font-size:28px; display:block; margin-bottom:10px; color:#c3cad8; } .empty a { color:var(--nis-brand); font-weight:700; }
.tt-wrap { overflow:auto; }
.tt { width:100%; border-collapse:separate; border-spacing:0; table-layout:fixed; min-width:720px; }
.tt th { background:var(--nis-surface-2); font-size:11.5px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); padding:12px; border-bottom:1px solid var(--nis-line); text-align:center; }
.tt th.ph, .tt td.ph { width:130px; text-align:left; }
.tt td { border-bottom:1px solid var(--nis-line); border-right:1px solid var(--nis-line); padding:6px; height:76px; vertical-align:top; }
.tt td:last-child { border-right:0; } .tt tr:last-child td { border-bottom:0; }
.tt td.ph { background:var(--nis-surface-2); padding:10px 12px; } .ph b { display:block; font-size:13.5px; color:var(--nis-navy); } .ph small { font-size:11.5px; color:var(--nis-muted); }
.brk td { height:38px; } .brk-cell { text-align:center; font-size:12px; font-weight:700; letter-spacing:1px; text-transform:uppercase; color:var(--nis-muted); background:repeating-linear-gradient(45deg, #f7f8fb 0 10px, #fff 10px 20px); vertical-align:middle !important; }
.slot { cursor:pointer; } .slot.ro { cursor:default; } .slot:hover .free { opacity:1; }
.les { height:100%; border-radius:10px; padding:8px 10px; background:color-mix(in srgb, var(--c) 10%, white); border-left:4px solid var(--c); display:flex; flex-direction:column; justify-content:center; gap:2px; }
.les b { font-size:13px; color:var(--nis-ink); line-height:1.2; } .les small { font-size:11.5px; color:var(--nis-muted); }
.free { height:100%; display:grid; place-items:center; color:#c3cad8; opacity:0; transition:opacity .15s; border:1.5px dashed var(--nis-line-2); border-radius:10px; }
.mt { margin-top:14px; } .grow { flex:1; } .danger { color:var(--nis-danger); border-color:#f5c2c0; }
.lt { width:100%; border-collapse:collapse; font-size:13px; } .lt th { text-align:left; font-size:11px; text-transform:uppercase; color:var(--nis-muted); padding:6px 4px; border-bottom:1px solid var(--nis-line); }
.lt td { padding:6px 4px; border-bottom:1px solid var(--nis-line); vertical-align:middle; }
.sm { height:34px; font-size:13px; } .num { width:58px; }
.sub { font-size:13px; font-weight:800; color:var(--nis-navy); margin-bottom:8px; }
.addgrid { display:grid; grid-template-columns:1fr 1fr; gap:8px; } .span2 { grid-column:span 2; }
.mini { display:flex; flex-direction:column; gap:4px; font-size:11.5px; font-weight:700; color:var(--nis-muted); }
.radio { display:flex; align-items:center; gap:8px; font-size:13.5px; padding:4px 0; cursor:pointer; }
.pv p { font-size:13.5px; margin-bottom:8px; } .pv ul { margin:6px 0 0 18px; font-size:12.5px; } .okline { color:#15803d; font-weight:700; }
.cov { display:grid; grid-template-columns:1fr 180px 20px; gap:10px; align-items:center; padding:10px 0; border-bottom:1px solid var(--nis-line); }
.cov small { color:var(--nis-muted); } .saved { color:#16a34a; }
</style>
