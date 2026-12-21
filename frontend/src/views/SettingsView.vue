<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '@/lib/api'
import { rows, fmtDate } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import SystemHealthPanel from '@/components/app/SystemHealthPanel.vue'

const toast = useToast()
const tab = ref<'school' | 'campuses' | 'terms' | 'classes' | 'fees' | 'grades' | 'comments' | 'system'>('school')
const profile = reactive<any>({}); const profileId = ref(0); const years = ref<any[]>([]); const terms = ref<any[]>([]); const classes = ref<any[]>([]); const programs = ref<any[]>([]); const fees = ref<any[]>([]); const grades = ref<any[]>([]); const periods = ref<any[]>([])
const discounts = ref<any[]>([]); const studentsAll = ref<any[]>([]); const campuses = ref<any[]>([])
const scales = ref<any[]>([]); const scaleSel = ref<string>('default'); const teachers = ref<any[]>([]); const comments = ref<any[]>([])
const loadError = ref(''); const saving = ref(false)
async function load() {
  try {
    const [p, y, t, c, pr, f, g, pe, d, st, cp] = await Promise.all([api.get('/school-profile/'), api.get('/academic-years/'), api.get('/terms/'), api.get('/classes/?page_size=200'), api.get('/programs/'), api.get('/fee-items/?page_size=200'), api.get('/grades/', { params: { scale: scaleSel.value } }), api.get('/periods/'), api.get('/fee-discounts/?page_size=300'), api.get('/students/?page_size=500'), api.get('/campuses/')])
    const sp = rows(p.data)[0] || {}; Object.assign(profile, sp); profileId.value = sp.id || 0
    years.value = rows(y.data); terms.value = rows(t.data); classes.value = rows(c.data); programs.value = rows(pr.data); fees.value = rows(f.data); grades.value = rows(g.data); periods.value = rows(pe.data); discounts.value = rows(d.data); studentsAll.value = rows(st.data); campuses.value = rows(cp.data)
    const [sc, sf, cb] = await Promise.allSettled([api.get('/grade-scales/'), api.get('/staff/', { params: { page_size: 300 } }), api.get('/comment-bank/')])
    if (sc.status === 'fulfilled') scales.value = rows(sc.value.data)
    if (sf.status === 'fulfilled') teachers.value = rows(sf.value.data).filter((x: any) => x.user_active !== false && ['teacher', 'head', 'admin'].includes(x.role))
    if (cb.status === 'fulfilled') comments.value = rows(cb.value.data)
  } catch (e: any) { loadError.value = e?.response?.status === 403 ? 'Settings are only available to administrators.' : errMsg(e) }
}
onMounted(load)
const route = useRoute()
if (['school', 'campuses', 'terms', 'classes', 'fees', 'grades', 'comments', 'system'].includes(String(route.query.tab))) tab.value = route.query.tab as any
async function saveProfile() { saving.value = true; try { const body = { name: profile.name, short_name: profile.short_name, motto: profile.motto, address: profile.address, phone: profile.phone, email: profile.email, website: profile.website, sms_sender_id: (profile.sms_sender_id || '').trim(), sms_provider: profile.sms_provider || '', assessment_method: profile.assessment_method, ca_weight: Number(profile.ca_weight) || 30 }; if (profileId.value) await api.patch(`/school-profile/${profileId.value}/`, body); else { const { data } = await api.post('/school-profile/', body); profileId.value = data.id } toast.success('School profile saved') } catch (e) { toast.error(errMsg(e)) } finally { saving.value = false } }
async function setCurrent(t: any) { try { for (const o of terms.value.filter(x => x.is_current && x.id !== t.id)) await api.patch(`/terms/${o.id}/`, { is_current: false }); await api.patch(`/terms/${t.id}/`, { is_current: true }); toast.success(`${t.name} is now the current term`); await load() } catch (e) { toast.error(errMsg(e)) } }
async function patchRow(url: string, row: any, fields: string[]) { try { const body: any = {}; fields.forEach(f => (body[f] = row[f])); await api.patch(`${url}/${row.id}/`, body); toast.success('Saved') } catch (e) { toast.error(errMsg(e)) } }
const newFee = reactive({ name: '', category: 'tuition', amount: '', school_class: '', is_recurring_per_term: true })
async function addFee() { if (!newFee.name || !newFee.amount) return toast.error('Name and amount are required.'); try { await api.post('/fee-items/', { ...newFee, school_class: newFee.school_class || null, is_active: true }); toast.success('Fee item added'); Object.assign(newFee, { name: '', amount: '' }); await load() } catch (e) { toast.error(errMsg(e)) } }
const newDiscount = reactive({ student: '', term: '', name: '', kind: 'percent', value: '', reason: '' })
async function addDiscount() {
  if (!newDiscount.student || !newDiscount.name || !newDiscount.value) return toast.error('Student, discount name and value are required.')
  try {
    await api.post('/fee-discounts/', { ...newDiscount, student: Number(newDiscount.student), term: newDiscount.term || null, value: newDiscount.value, is_active: true })
    toast.success('Discount added'); Object.assign(newDiscount, { name: '', value: '', reason: '' }); await load()
  } catch (e) { toast.error(errMsg(e)) }
}
async function toggleDiscount(d: any) { try { await api.patch(`/fee-discounts/${d.id}/`, { is_active: d.is_active }); toast.success('Discount updated') } catch (e) { toast.error(errMsg(e)) } }
async function removeDiscount(d: any) { try { await api.delete(`/fee-discounts/${d.id}/`); toast.success('Discount removed'); await load() } catch (e) { toast.error(errMsg(e)) } }
const newCampus = reactive({ name: '', code: '', address: '', phone: '', head_name: '', is_active: true })
async function addCampus() {
  if (!newCampus.name.trim() || !newCampus.code.trim()) return toast.error('Campus name and code are required.')
  try { await api.post('/campuses/', { ...newCampus }); toast.success('Campus added'); Object.assign(newCampus, { name: '', code: '', address: '', phone: '', head_name: '' }); await load() } catch (e) { toast.error(errMsg(e)) }
}
async function saveCampus(c: any) { try { await api.patch(`/campuses/${c.id}/`, { name: c.name, code: c.code, address: c.address, phone: c.phone, head_name: c.head_name, is_active: c.is_active }); toast.success('Campus saved') } catch (e) { toast.error(errMsg(e)) } }
async function removeCampus(c: any) { try { await api.delete(`/campuses/${c.id}/`); toast.success('Campus removed'); await load() } catch (e) { toast.error(errMsg(e)) } }

// ---- confirm + delete helper ----
async function removeRow(url: string, row: any, label: string) {
  if (!window.confirm(`Delete ${label}? This cannot be undone.`)) return
  try { await api.delete(`${url}/${row.id}/`); toast.success(`${label} deleted`); await load() } catch (e) { toast.error(errMsg(e)) }
}
// ---- academic years & terms ----
const newYear = reactive({ name: '', start_date: '', end_date: '' })
async function addYear() {
  if (!newYear.name.trim() || !newYear.start_date || !newYear.end_date) return toast.error('Year name, start and end dates are required.')
  try { await api.post('/academic-years/', { ...newYear, is_current: false }); toast.success('Academic year added'); Object.assign(newYear, { name: '', start_date: '', end_date: '' }); await load() } catch (e) { toast.error(errMsg(e)) }
}
async function setCurrentYear(y: any) { try { for (const o of years.value.filter(x => x.is_current && x.id !== y.id)) await api.patch(`/academic-years/${o.id}/`, { is_current: false }); await api.patch(`/academic-years/${y.id}/`, { is_current: true }); toast.success(`${y.name} is now the current year`); await load() } catch (e) { toast.error(errMsg(e)) } }
const newTerm = reactive<any>({ academic_year: '', name: 'first', start_date: '', end_date: '', vacation_date: '', reopening_date: '' })
async function addTerm() {
  if (!newTerm.academic_year || !newTerm.start_date || !newTerm.end_date) return toast.error('Pick the year and enter the start and end dates.')
  try { await api.post('/terms/', { ...newTerm, vacation_date: newTerm.vacation_date || null, reopening_date: newTerm.reopening_date || null, is_current: false }); toast.success('Term added'); Object.assign(newTerm, { start_date: '', end_date: '', vacation_date: '', reopening_date: '' }); await load() } catch (e) { toast.error(errMsg(e)) }
}
// ---- programs & classes ----
const newProgram = reactive({ name: '', code: '', level: 0 })
async function addProgram() {
  if (!newProgram.name.trim() || !newProgram.code.trim()) return toast.error('Program name and code are required.')
  try { await api.post('/programs/', { ...newProgram, is_active: true }); toast.success('Program added'); Object.assign(newProgram, { name: '', code: '', level: 0 }); await load() } catch (e) { toast.error(errMsg(e)) }
}
const newClass = reactive<any>({ program: '', name: '', capacity: 40, class_teacher: '', grade_scale: '' })
async function addClass() {
  if (!newClass.program || !newClass.name.trim()) return toast.error('Pick the program and enter the class name.')
  try { await api.post('/classes/', { ...newClass, class_teacher: newClass.class_teacher || null, grade_scale: newClass.grade_scale || null, is_active: true }); toast.success('Class added'); Object.assign(newClass, { name: '', class_teacher: '', grade_scale: '' }); await load() } catch (e) { toast.error(errMsg(e)) }
}
async function saveClass(c: any) { try { await api.patch(`/classes/${c.id}/`, { name: c.name, capacity: c.capacity, class_teacher: c.class_teacher || null, grade_scale: c.grade_scale || null, is_active: c.is_active }); toast.success('Class saved') } catch (e) { toast.error(errMsg(e)) } }
// ---- grading scales ----
async function loadGrades() { try { grades.value = rows((await api.get('/grades/', { params: { scale: scaleSel.value } })).data) } catch (e) { toast.error(errMsg(e)) } }
const currentScale = () => scales.value.find(x => String(x.id) === scaleSel.value)
const newGrade = reactive({ name: '', min_score: '', max_score: '', remark: '', is_pass: true })
async function addGrade() {
  if (!newGrade.name.trim() || newGrade.min_score === '' || newGrade.max_score === '') return toast.error('Grade, from % and to % are required.')
  try { await api.post('/grades/', { ...newGrade, min_score: Number(newGrade.min_score), max_score: Number(newGrade.max_score), scale: scaleSel.value === 'default' ? null : Number(scaleSel.value) }); toast.success('Grade added'); Object.assign(newGrade, { name: '', min_score: '', max_score: '', remark: '' }); await loadGrades() } catch (e) { toast.error(errMsg(e)) }
}
async function removeGrade(g: any) { if (!window.confirm(`Delete grade ${g.name}?`)) return; try { await api.delete(`/grades/${g.id}/`); toast.success('Grade deleted'); await loadGrades() } catch (e) { toast.error(errMsg(e)) } }
const newScale = reactive({ name: '', description: '', copy_default: true })
async function addScale() {
  if (!newScale.name.trim()) return toast.error('Give the new scale a name.')
  try { const { data } = await api.post('/grade-scales/', { ...newScale }); toast.success('Grading scale created'); Object.assign(newScale, { name: '', description: '' }); scaleSel.value = String(data.id); await load() } catch (e) { toast.error(errMsg(e)) }
}
async function saveScaleClasses(sc: any) { try { await api.patch(`/grade-scales/${sc.id}/`, { classes: sc.class_ids }); toast.success('Classes assigned to this scale'); await load() } catch (e) { toast.error(errMsg(e)) } }
function toggleScaleClass(sc: any, id: number) { sc.class_ids = sc.class_ids.includes(id) ? sc.class_ids.filter((x: number) => x !== id) : [...sc.class_ids, id] }
async function removeScale(sc: any) { if (!window.confirm(`Delete the "${sc.name}" scale? Its classes go back to the default scale.`)) return; try { await api.delete(`/grade-scales/${sc.id}/`); scaleSel.value = 'default'; toast.success('Scale deleted'); await load() } catch (e) { toast.error(errMsg(e)) } }
// ---- comment bank ----
const commentCats: Record<string, string> = { conduct: 'Conduct', attitude: 'Attitude', interest: 'Interest', class_teacher: "Class teacher's remark", head_teacher: "Headmaster's remark" }
const commentCat = ref('conduct'); const newComment = ref('')
async function addComment() {
  if (!newComment.value.trim()) return toast.error('Type the comment first.')
  try { await api.post('/comment-bank/', { category: commentCat.value, text: newComment.value.trim(), is_active: true }); newComment.value = ''; toast.success('Comment added'); await load() } catch (e) { toast.error(errMsg(e)) }
}
async function saveComment(c: any) { try { await api.patch(`/comment-bank/${c.id}/`, { text: c.text, is_active: c.is_active }); toast.success('Saved') } catch (e) { toast.error(errMsg(e)) } }
const yearName = (id: number) => years.value.find(y => y.id === id)?.name || ''
const tl: Record<string, string> = { first: 'First Term', second: 'Second Term', third: 'Third Term' }
</script>

<template>
  <div>
    <PageHeader eyebrow="Administration" title="School settings" subtitle="Profile, academic calendar, classes, fees and grading" />
    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <div v-else class="layout">
      <nav class="tabs" data-tour="set.tabs">
        <button v-for="t in [['school','School profile','fa-school'],['campuses','Campuses','fa-building-columns'],['terms','Academic years & terms','fa-calendar-days'],['classes','Programs & classes','fa-chalkboard'],['fees','Fee items','fa-receipt'],['grades','Grading & periods','fa-graduation-cap'],['comments','Comment bank','fa-comment-dots'],['system','Backups & health','fa-heart-pulse']]" :key="t[0]" :class="{ on: tab === t[0] }" @click="tab = t[0] as any"><i class="fa-solid" :class="t[2]"></i>{{ t[1] }}</button>
      </nav>
      <section class="ui-card pad" data-tour="set.panel">
        <template v-if="tab === 'school'">
          <h3 class="ui-h2">School profile</h3><p class="ui-hint mb">Shown on the website, report cards and SMS sender details.</p>
          <div class="formgrid">
            <div class="ui-field span2"><label class="ui-label">School name</label><input class="ui-input" v-model="profile.name" /></div>
            <div class="ui-field"><label class="ui-label">Short name</label><input class="ui-input" v-model="profile.short_name" /></div>
            <div class="ui-field"><label class="ui-label">Motto</label><input class="ui-input" v-model="profile.motto" /></div>
            <div class="ui-field"><label class="ui-label">Phone</label><input class="ui-input" v-model="profile.phone" /></div>
            <div class="ui-field"><label class="ui-label">Email</label><input class="ui-input" v-model="profile.email" /></div>
            <div class="ui-field span2"><label class="ui-label">Address</label><input class="ui-input" v-model="profile.address" /></div>
            <div class="ui-field span2"><label class="ui-label">Website</label><input class="ui-input" v-model="profile.website" /></div>
          </div>
          <h3 class="ui-h2 mt">SMS settings</h3><p class="ui-hint mb">The sender ID is the name parents see on texts from the school (up to 11 letters or numbers, no spaces). It must be approved by your SMS provider. See <b>Messaging → Usage</b> for units sent.</p>
          <div class="formgrid">
            <div class="ui-field"><label class="ui-label">SMS sender ID</label><input class="ui-input" v-model="profile.sms_sender_id" maxlength="11" placeholder="e.g. NISDAS" /></div>
            <div class="ui-field"><label class="ui-label">SMS provider</label><select class="ui-select" v-model="profile.sms_provider"><option v-for="p in ['Hubtel','Arkesel','mNotify','Twilio','Other']" :key="p" :value="p">{{ p }}</option></select></div>
          </div>
          <div class="actions"><button class="ui-btn ui-btn-primary" :disabled="saving" @click="saveProfile"><span v-if="saving" class="ui-spin"></span><template v-else>Save profile</template></button></div>
        </template>

        <template v-else-if="tab === 'campuses'">
          <h3 class="ui-h2">Campuses</h3><p class="ui-hint mb">Use campuses when the school runs more than one site. Classes and students can be assigned to a campus.</p>
          <table class="t" v-if="campuses.length"><thead><tr><th>Name</th><th>Code</th><th>Head</th><th>Phone</th><th>Active</th><th></th></tr></thead>
            <tbody><tr v-for="c in campuses" :key="c.id">
              <td><input class="ui-input" v-model="c.name" @blur="saveCampus(c)" /></td>
              <td><input class="ui-input xs" v-model="c.code" @blur="saveCampus(c)" /></td>
              <td><input class="ui-input" v-model="c.head_name" @blur="saveCampus(c)" /></td>
              <td><input class="ui-input xs" v-model="c.phone" @blur="saveCampus(c)" /></td>
              <td><input type="checkbox" v-model="c.is_active" @change="saveCampus(c)" /></td>
              <td><button class="ui-btn ui-btn-ghost xs" @click="removeCampus(c)"><i class="fa-regular fa-trash-can"></i></button></td>
            </tr></tbody></table>
          <p v-else class="ui-hint">No campuses yet. Add the first one below.</p>
          <div class="addrow campus-row">
            <input class="ui-input" v-model="newCampus.name" placeholder="Campus name" />
            <input class="ui-input" v-model="newCampus.code" placeholder="Code" />
            <input class="ui-input" v-model="newCampus.head_name" placeholder="Campus head" />
            <input class="ui-input" v-model="newCampus.phone" placeholder="Phone" />
            <button class="ui-btn ui-btn-primary" @click="addCampus">Add campus</button>
          </div>
        </template>

        <template v-else-if="tab === 'terms'">
          <h3 class="ui-h2">Academic years & terms</h3><p class="ui-hint mb">The current term drives billing, attendance and exams.</p>
          <div v-for="y in years" :key="y.id" class="yr">
            <header><b>{{ y.name }}</b><small>{{ fmtDate(y.start_date) }} – {{ fmtDate(y.end_date) }}</small><span v-if="y.is_current" class="ui-badge ui-badge-navy">Current year</span>
              <button v-else class="ui-btn ui-btn-ghost xs" @click="setCurrentYear(y)">Make current</button>
              <button v-if="!y.is_current" class="ui-btn ui-btn-ghost xs" title="Delete year" @click="removeRow('/academic-years', y, y.name)"><i class="fa-regular fa-trash-can"></i></button></header>
            <ul><li v-for="t in terms.filter(t => t.academic_year === y.id)" :key="t.id" :class="{ cur: t.is_current }"><span class="tn">{{ tl[t.name] || t.name }}</span>
              <input class="ui-input dt" type="date" v-model="t.start_date" @change="patchRow('/terms', t, ['start_date'])" title="Start" />
              <input class="ui-input dt" type="date" v-model="t.end_date" @change="patchRow('/terms', t, ['end_date'])" title="End" />
              <input class="ui-input dt" type="date" v-model="t.reopening_date" @change="patchRow('/terms', t, ['reopening_date'])" title="Next term reopens" />
              <span v-if="t.is_current" class="ui-badge ui-badge-green">Current</span><template v-else><button class="ui-btn ui-btn-ghost xs" @click="setCurrent(t)">Make current</button><button class="ui-btn ui-btn-ghost xs" title="Delete term" @click="removeRow('/terms', t, tl[t.name] || t.name)"><i class="fa-regular fa-trash-can"></i></button></template></li>
              <li v-if="!terms.some(t => t.academic_year === y.id)"><small>No terms yet. Add them below.</small></li></ul>
          </div>
          <p class="ui-hint">Term dates: start, end and the date the next term reopens (printed on report cards).</p>
          <h3 class="ui-h2 mt">Add an academic year</h3>
          <div class="addrow year-row"><input class="ui-input" v-model="newYear.name" placeholder="e.g. 2027/2028" /><input class="ui-input" type="date" v-model="newYear.start_date" title="Start date" /><input class="ui-input" type="date" v-model="newYear.end_date" title="End date" /><button class="ui-btn ui-btn-primary" @click="addYear">Add year</button></div>
          <h3 class="ui-h2 mt">Add a term</h3>
          <div class="addrow term-row">
            <select class="ui-select" v-model="newTerm.academic_year"><option value="">Academic year</option><option v-for="y in years" :key="y.id" :value="y.id">{{ y.name }}</option></select>
            <select class="ui-select" v-model="newTerm.name"><option value="first">First Term</option><option value="second">Second Term</option><option value="third">Third Term</option></select>
            <input class="ui-input" type="date" v-model="newTerm.start_date" title="Start date" /><input class="ui-input" type="date" v-model="newTerm.end_date" title="End date" />
            <input class="ui-input" type="date" v-model="newTerm.reopening_date" title="Next term reopens (optional)" />
            <button class="ui-btn ui-btn-primary" @click="addTerm">Add term</button>
          </div>
        </template>

        <template v-else-if="tab === 'classes'">
          <h3 class="ui-h2">Programs & classes</h3><p class="ui-hint mb">Edit inline; changes save when you leave a field. A class can only be deleted when it has no students, exams or homework.</p>
          <div v-for="p in programs" :key="p.id" class="yr">
            <header><b>{{ p.name }}</b><small>{{ p.code }} · {{ classes.filter(c => c.program === p.id).length }} classes</small>
              <label class="chk"><input type="checkbox" v-model="p.is_active" @change="patchRow('/programs', p, ['is_active'])" /> Active</label>
              <button class="ui-btn ui-btn-ghost xs" title="Delete program" @click="removeRow('/programs', p, p.name)"><i class="fa-regular fa-trash-can"></i></button></header>
            <table class="t"><thead><tr><th>Class</th><th>Capacity</th><th>Class teacher</th><th>Grading scale</th><th>Students</th><th>Active</th><th></th></tr></thead>
              <tbody><tr v-for="c in classes.filter(c => c.program === p.id)" :key="c.id">
                <td><input class="ui-input" v-model="c.name" @blur="saveClass(c)" /></td>
                <td><input class="ui-input xs" type="number" v-model.number="c.capacity" @blur="saveClass(c)" /></td>
                <td><select class="ui-select" v-model="c.class_teacher" @change="saveClass(c)"><option :value="null">None</option><option v-for="t in teachers" :key="t.user" :value="t.user">{{ t.full_name }}</option></select></td>
                <td><select class="ui-select" v-model="c.grade_scale" @change="saveClass(c)"><option :value="null">Default scale</option><option v-for="sc in scales" :key="sc.id" :value="sc.id">{{ sc.name }}</option></select></td>
                <td>{{ c.student_count }}</td>
                <td><input type="checkbox" v-model="c.is_active" @change="saveClass(c)" /></td>
                <td><button class="ui-btn ui-btn-ghost xs" title="Delete class" @click="removeRow('/classes', c, c.name)"><i class="fa-regular fa-trash-can"></i></button></td></tr></tbody></table>
          </div>
          <h3 class="ui-h2 mt">Add a class</h3>
          <div class="addrow class-row">
            <select class="ui-select" v-model="newClass.program"><option value="">Program</option><option v-for="p in programs" :key="p.id" :value="p.id">{{ p.name }}</option></select>
            <input class="ui-input" v-model="newClass.name" placeholder="Class name, e.g. JHS 1B" />
            <input class="ui-input" type="number" v-model.number="newClass.capacity" placeholder="Capacity" />
            <select class="ui-select" v-model="newClass.class_teacher"><option value="">Class teacher</option><option v-for="t in teachers" :key="t.user" :value="t.user">{{ t.full_name }}</option></select>
            <select class="ui-select" v-model="newClass.grade_scale"><option value="">Default scale</option><option v-for="sc in scales" :key="sc.id" :value="sc.id">{{ sc.name }}</option></select>
            <button class="ui-btn ui-btn-primary" @click="addClass">Add class</button>
          </div>
          <h3 class="ui-h2 mt">Add a program</h3>
          <div class="addrow prog-row"><input class="ui-input" v-model="newProgram.name" placeholder="Program name, e.g. Kindergarten" /><input class="ui-input" v-model="newProgram.code" maxlength="6" placeholder="Code, e.g. KG" /><input class="ui-input" type="number" v-model.number="newProgram.level" placeholder="Order" title="Order in lists (lower first)" /><button class="ui-btn ui-btn-primary" @click="addProgram">Add program</button></div>
        </template>

        <template v-else-if="tab === 'fees'">
          <h3 class="ui-h2">Fee items</h3><p class="ui-hint mb">Items used when building invoices. Amounts in GHS. Optional items (bus, boarding, lunch…) are billed only to the students picked in Fees &amp; billing › Optional fees.</p>
          <table class="t"><thead><tr><th>Item</th><th>Category</th><th>Class</th><th>Amount</th><th>Per term</th><th title="Billed only to students who take it (bus, boarding, lunch…). Choose them in Fees &amp; billing › Optional fees.">Optional</th><th>Active</th><th></th></tr></thead>
            <tbody><tr v-for="f in fees" :key="f.id"><td><input class="ui-input" v-model="f.name" @blur="patchRow('/fee-items', f, ['name'])" /></td><td><select class="ui-select" v-model="f.category" @change="patchRow('/fee-items', f, ['category'])"><option v-for="c in ['tuition','exam','pta','ict','sports','uniform','books','feeding','transport','other']" :key="c" :value="c">{{ c }}</option></select></td><td><select class="ui-select" v-model="f.school_class" @change="patchRow('/fee-items', f, ['school_class'])"><option :value="null">All classes</option><option v-for="c in classes" :key="c.id" :value="c.id">{{ c.name }}</option></select></td><td><input class="ui-input xs" v-model="f.amount" @blur="patchRow('/fee-items', f, ['amount'])" /></td><td><input type="checkbox" v-model="f.is_recurring_per_term" @change="patchRow('/fee-items', f, ['is_recurring_per_term'])" /></td><td><input type="checkbox" v-model="f.is_optional" @change="patchRow('/fee-items', f, ['is_optional'])" /></td><td><input type="checkbox" v-model="f.is_active" @change="patchRow('/fee-items', f, ['is_active'])" /></td><td><button class="ui-btn ui-btn-ghost xs" title="Delete fee item" @click="removeRow('/fee-items', f, f.name)"><i class="fa-regular fa-trash-can"></i></button></td></tr></tbody></table>
          <div class="addrow"><input class="ui-input" v-model="newFee.name" placeholder="New fee item" /><select class="ui-select" v-model="newFee.category"><option v-for="c in ['tuition','exam','pta','ict','sports','uniform','books','feeding','transport','other']" :key="c" :value="c">{{ c }}</option></select><select class="ui-select" v-model="newFee.school_class"><option value="">All classes</option><option v-for="c in classes" :key="c.id" :value="c.id">{{ c.name }}</option></select><input class="ui-input" v-model="newFee.amount" placeholder="Amount" inputmode="decimal" /><button class="ui-btn ui-btn-primary" @click="addFee">Add</button></div>

          <h3 class="ui-h2 mt">Discounts & scholarships</h3><p class="ui-hint mb">Percentage or fixed waivers applied automatically when invoices are generated.</p>
          <table class="t"><thead><tr><th>Student</th><th>Discount</th><th>Value</th><th>Term</th><th>Active</th><th></th></tr></thead>
            <tbody>
              <tr v-for="d in discounts" :key="d.id">
                <td><b>{{ d.student_name }}</b><small>{{ d.student_admission }}</small></td>
                <td>{{ d.name }}<small v-if="d.reason"> · {{ d.reason }}</small></td>
                <td>{{ d.value }}{{ d.kind === 'percent' ? '%' : ' GHS' }}</td>
                <td>{{ d.term ? tl[d.term_name] || d.term_name : 'All terms' }}</td>
                <td><input type="checkbox" v-model="d.is_active" @change="toggleDiscount(d)" /></td>
                <td><button class="ui-btn ui-btn-ghost xs" title="Remove" @click="removeDiscount(d)"><i class="fa-regular fa-trash-can"></i></button></td>
              </tr>
            </tbody>
          </table>
          <div class="addrow discount-row">
            <select class="ui-select" v-model="newDiscount.student"><option value="">Student</option><option v-for="s in studentsAll" :key="s.id" :value="s.id">{{ s.full_name }} ({{ s.admission_no }})</option></select>
            <input class="ui-input" v-model="newDiscount.name" placeholder="Discount / scholarship name" />
            <select class="ui-select" v-model="newDiscount.kind"><option value="percent">Percent</option><option value="fixed">Fixed GHS</option></select>
            <input class="ui-input" v-model="newDiscount.value" placeholder="Value" inputmode="decimal" />
            <select class="ui-select" v-model="newDiscount.term"><option value="">All terms</option><option v-for="t in terms" :key="t.id" :value="t.id">{{ tl[t.name] }} · {{ yearName(t.academic_year) }}</option></select>
            <button class="ui-btn ui-btn-primary" @click="addDiscount">Add discount</button>
          </div>
        </template>

        <template v-else-if="tab === 'grades'">
          <h3 class="ui-h2">Report cards</h3><p class="ui-hint mb">How each subject mark is worked out on terminal report cards.</p>
          <div class="assess">
            <label class="am" :class="{ on: profile.assessment_method === 'ca_exam' }">
              <input type="radio" value="ca_exam" v-model="profile.assessment_method" @change="saveProfile" />
              <span><b>Class score + exam</b><small>Continuous assessment counts for {{ profile.ca_weight || 30 }}%, the end-of-term exam for {{ 100 - (profile.ca_weight || 30) }}%. The usual GES layout.</small></span>
            </label>
            <label class="am" :class="{ on: profile.assessment_method === 'weighted' }">
              <input type="radio" value="weighted" v-model="profile.assessment_method" @change="saveProfile" />
              <span><b>Weighted exam types</b><small>Every exam in the term counts by its own weight (Class Test 20%, Mid-term 30%, End-of-term 50%).</small></span>
            </label>
          </div>
          <div class="split-w" v-if="profile.assessment_method === 'ca_exam'">
            <label class="ui-label">Class score weight</label>
            <input class="ui-input xs" type="number" min="0" max="100" v-model.number="profile.ca_weight" @blur="saveProfile" />
            <span class="ui-hint">% &nbsp;·&nbsp; the exam takes the remaining <b>{{ 100 - (profile.ca_weight || 30) }}%</b></span>
          </div>

          <h3 class="ui-h2 mt">Grading scales</h3><p class="ui-hint mb">Every class uses the default scale unless you give it its own (for example a lower-primary scale). Ranges are inclusive percentages.</p>
          <div class="scalebar">
            <select class="ui-select" v-model="scaleSel" @change="loadGrades"><option value="default">Default scale (all other classes)</option><option v-for="sc in scales" :key="sc.id" :value="String(sc.id)">{{ sc.name }} ({{ sc.class_ids.length }} classes)</option></select>
            <button v-if="currentScale()" class="ui-btn ui-btn-ghost xs" @click="removeScale(currentScale())"><i class="fa-regular fa-trash-can"></i> Delete scale</button>
          </div>
          <table class="t"><thead><tr><th>Grade</th><th>From %</th><th>To %</th><th>Remark</th><th>Pass</th><th></th></tr></thead>
            <tbody><tr v-for="g in grades" :key="g.id"><td><input class="ui-input xs" v-model="g.name" maxlength="4" @blur="patchRow('/grades', g, ['name'])" /></td><td><input class="ui-input xs" type="number" v-model.number="g.min_score" @blur="patchRow('/grades', g, ['min_score'])" /></td><td><input class="ui-input xs" type="number" v-model.number="g.max_score" @blur="patchRow('/grades', g, ['max_score'])" /></td><td><input class="ui-input" v-model="g.remark" @blur="patchRow('/grades', g, ['remark'])" /></td><td><input type="checkbox" v-model="g.is_pass" @change="patchRow('/grades', g, ['is_pass'])" /></td><td><button class="ui-btn ui-btn-ghost xs" title="Delete grade" @click="removeGrade(g)"><i class="fa-regular fa-trash-can"></i></button></td></tr>
              <tr v-if="!grades.length"><td colspan="6" class="ui-hint">No grades in this scale yet. Add them below.</td></tr></tbody></table>
          <div class="addrow grade-row"><input class="ui-input" v-model="newGrade.name" maxlength="4" placeholder="Grade, e.g. A1" /><input class="ui-input" type="number" v-model="newGrade.min_score" placeholder="From %" /><input class="ui-input" type="number" v-model="newGrade.max_score" placeholder="To %" /><input class="ui-input" v-model="newGrade.remark" placeholder="Remark, e.g. Excellent" /><label class="chk"><input type="checkbox" v-model="newGrade.is_pass" /> Pass</label><button class="ui-btn ui-btn-primary" @click="addGrade">Add grade</button></div>
          <div v-if="currentScale()" class="assign">
            <b>Classes using "{{ currentScale().name }}"</b>
            <div class="chips"><label v-for="c in classes" :key="c.id" class="chip" :class="{ on: currentScale().class_ids.includes(c.id) }"><input type="checkbox" :checked="currentScale().class_ids.includes(c.id)" @change="toggleScaleClass(currentScale(), c.id)" />{{ c.name }}</label></div>
            <button class="ui-btn ui-btn-primary" @click="saveScaleClasses(currentScale())">Save class assignment</button>
          </div>
          <h3 class="ui-h2 mt">New grading scale</h3>
          <div class="addrow scale-row"><input class="ui-input" v-model="newScale.name" placeholder="Scale name, e.g. Lower Primary" /><input class="ui-input" v-model="newScale.description" placeholder="Description (optional)" /><label class="chk"><input type="checkbox" v-model="newScale.copy_default" /> Start from the default grades</label><button class="ui-btn ui-btn-primary" @click="addScale">Create scale</button></div>
          <h3 class="ui-h2 mt">Timetable periods</h3>
          <table class="t"><thead><tr><th>#</th><th>Period</th><th>Start</th><th>End</th><th>Break</th></tr></thead>
            <tbody><tr v-for="p in periods" :key="p.id"><td>{{ p.position }}</td><td><input class="ui-input" v-model="p.name" @blur="patchRow('/periods', p, ['name'])" /></td><td><input class="ui-input xs" type="time" v-model="p.start_time" @blur="patchRow('/periods', p, ['start_time'])" /></td><td><input class="ui-input xs" type="time" v-model="p.end_time" @blur="patchRow('/periods', p, ['end_time'])" /></td><td><input type="checkbox" v-model="p.is_break" @change="patchRow('/periods', p, ['is_break'])" /></td></tr></tbody></table>
        </template>

        <template v-else-if="tab === 'comments'">
          <h3 class="ui-h2">Comment bank</h3><p class="ui-hint mb">Ready-made remarks teachers can pick when writing report cards. Untick a comment to hide it without deleting it.</p>
          <div v-for="(label, key) in commentCats" :key="key" class="yr">
            <header><b>{{ label }}</b><small>{{ comments.filter(c => c.category === key).length }} comments</small></header>
            <table class="t"><tbody><tr v-for="c in comments.filter(c => c.category === key)" :key="c.id">
              <td><input class="ui-input" v-model="c.text" @blur="saveComment(c)" /></td>
              <td class="w60"><input type="checkbox" v-model="c.is_active" @change="saveComment(c)" title="Active" /></td>
              <td class="w60"><button class="ui-btn ui-btn-ghost xs" title="Delete" @click="removeRow('/comment-bank', c, 'this comment')"><i class="fa-regular fa-trash-can"></i></button></td></tr></tbody></table>
          </div>
          <div class="addrow comment-row"><select class="ui-select" v-model="commentCat"><option v-for="(label, key) in commentCats" :key="key" :value="key">{{ label }}</option></select><input class="ui-input" v-model="newComment" maxlength="240" placeholder="New comment, e.g. Hardworking and respectful" @keyup.enter="addComment" /><button class="ui-btn ui-btn-primary" @click="addComment">Add comment</button></div>
        </template>

        <SystemHealthPanel v-else />
      </section>
    </div>
  </div>
</template>

<style scoped>
.layout { display:grid; grid-template-columns:240px minmax(0,1fr); gap:18px; align-items:start; } @media (max-width:900px){ .layout { grid-template-columns:1fr; } }
.tabs { display:flex; flex-direction:column; gap:4px; background:#fff; border:1px solid var(--nis-line); border-radius:14px; padding:8px; }
.tabs button { display:flex; align-items:center; gap:10px; text-align:left; padding:10px 12px; border-radius:10px; border:0; background:transparent; font:inherit; font-size:13.5px; font-weight:600; color:var(--nis-ink-2); cursor:pointer; } .tabs button i { width:16px; color:var(--nis-muted); } .tabs button.on { background:var(--nis-brand-soft); color:var(--nis-brand); } .tabs button.on i { color:var(--nis-brand); }
.pad { padding:22px 24px; } .mb { margin:4px 0 16px; } .mt { margin-top:26px; }
.formgrid { display:grid; grid-template-columns:1fr 1fr; gap:12px; } .span2 { grid-column:1/-1; } .actions { display:flex; justify-content:flex-end; margin-top:16px; }
.yr { border:1px solid var(--nis-line); border-radius:12px; margin-bottom:12px; overflow:hidden; } .yr header { display:flex; gap:12px; align-items:center; padding:10px 14px; background:var(--nis-surface-2); border-bottom:1px solid var(--nis-line); } .yr header small { color:var(--nis-muted); font-size:12.5px; flex:1; }
.yr ul { list-style:none; } .yr li { display:flex; gap:12px; align-items:center; padding:10px 14px; border-bottom:1px solid var(--nis-line); font-size:14px; } .yr li:last-child { border-bottom:0; } .yr li small { color:var(--nis-muted); flex:1; font-size:12.5px; } .yr li.cur { background:#f5fbf7; }
.ui-btn.xs { height:30px; padding:0 10px; font-size:12px; }
.t { width:100%; border-collapse:collapse; font-size:13.5px; } .t th { text-align:left; font-size:11px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); padding:8px 10px; border-bottom:1px solid var(--nis-line); } .t td { padding:6px 10px; border-bottom:1px solid var(--nis-line); } .ui-input.xs { width:90px; height:36px; } .t .ui-input { height:36px; }
.assess { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-bottom:12px; }
@media (max-width:900px){ .assess { grid-template-columns:1fr; } }
.am { display:flex; gap:10px; align-items:flex-start; padding:12px 14px; border:1.5px solid var(--nis-line-2); border-radius:12px; cursor:pointer; background:#fff; }
.am.on { border-color:var(--nis-royal); background:var(--nis-brand-soft); }
.am b { display:block; font-size:14px; color:var(--nis-navy); } .am small { font-size:12.5px; color:var(--nis-muted); line-height:1.45; display:block; margin-top:2px; }
.split-w { display:flex; align-items:center; gap:10px; margin-bottom:6px; } .split-w .ui-label { margin:0; }
.addrow { display:grid; grid-template-columns:1.5fr 1fr 1fr 110px auto; gap:8px; margin-top:12px; } .addrow .ui-input, .addrow .ui-select { height:40px; }
.discount-row { grid-template-columns:1.4fr 1.3fr 90px 90px 1fr auto; }
.campus-row { grid-template-columns:1.3fr 80px 1.2fr 1fr auto; }
.t td small { display:block; font-size:11px; color:var(--nis-muted); }
.year-row { grid-template-columns:1.2fr 1fr 1fr auto; } .term-row { grid-template-columns:1.1fr 1fr 1fr 1fr 1fr auto; }
.class-row { grid-template-columns:1fr 1.2fr 90px 1.1fr 1fr auto; } .prog-row { grid-template-columns:1.6fr 1fr 90px auto; }
.grade-row { grid-template-columns:110px 90px 90px 1.4fr 80px auto; } .scale-row { grid-template-columns:1.2fr 1.4fr auto auto; } .comment-row { grid-template-columns:1fr 2.4fr auto; }
@media (max-width:900px){ .addrow { grid-template-columns:1fr 1fr !important; } }
.yr li .tn { min-width:96px; font-weight:600; } .ui-input.dt { width:150px; height:34px; }
.chk { display:inline-flex; align-items:center; gap:6px; font-size:12.5px; color:var(--nis-ink-2); white-space:nowrap; }
.scalebar { display:flex; gap:10px; align-items:center; margin-bottom:10px; } .scalebar .ui-select { max-width:360px; height:40px; }
.assign { margin-top:16px; padding:14px; border:1px solid var(--nis-line); border-radius:12px; display:flex; flex-direction:column; gap:10px; align-items:flex-start; }
.chips { display:flex; flex-wrap:wrap; gap:6px; } .chip { display:inline-flex; gap:6px; align-items:center; padding:5px 10px; border:1px solid var(--nis-line-2); border-radius:999px; font-size:12.5px; cursor:pointer; } .chip.on { background:var(--nis-brand-soft); border-color:var(--nis-royal); }
.w60 { width:60px; } .t .ui-select { height:36px; }
.ui-btn.xs { height:30px; padding:0 9px; font-size:12px; }
</style>
