<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api } from '@/lib/api'
import { rows, ghs, fmtDate } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import { useAuthStore } from '@/stores/auth'

const emit = defineEmits<{ (e: 'changed'): void }>()
const toast = useToast()
const auth = useAuthStore() as any
const isAdmin = computed(() => !!(auth.user?.is_school_admin ?? ['superadmin', 'head', 'admin'].includes(auth.user?.role)))

const terms = ref<any[]>([]); const term = ref('')
const termName = (t: any) => `${t.name_display || t.name} ${t.academic_year_name || ''}`.trim()
const data = ref<any>(null); const busy = ref(false); const q = ref('')
const settings = reactive<any>({ sibling_order: 'eldest', sibling_stacks: true })

async function load() {
  busy.value = true
  try {
    data.value = (await api.get('/billing/siblings/', { params: { term: term.value || undefined, q: q.value || undefined } })).data
    settings.sibling_order = data.value.order; settings.sibling_stacks = data.value.stacks
  } catch (e) { toast.error(errMsg(e)) } finally { busy.value = false }
}

// rules
const rule = reactive({ child_number: '', kind: 'percent', value: '', applies_to: 'all' })
async function addRule() {
  if (!rule.child_number || !rule.value) return toast.error('Enter the child number (2 = second child) and the discount.')
  try { await api.post('/billing/sibling-rules/', rule); Object.assign(rule, { child_number: '', value: '' }); toast.success('Rule added'); await load() } catch (e) { toast.error(errMsg(e)) }
}
async function saveRule(r: any) {
  try { await api.patch(`/billing/sibling-rules/${r.id}/`, { kind: r.kind, value: r.value, applies_to: r.applies_to, is_active: r.is_active }); toast.success('Saved'); await load() } catch (e) { toast.error(errMsg(e)); load() }
}
async function delRule(r: any) { if (!confirm(`Delete the rule for child ${r.child_number}?`)) return; try { await api.delete(`/billing/sibling-rules/${r.id}/`); await load() } catch (e) { toast.error(errMsg(e)) } }
async function saveSettings() {
  try { await api.patch('/finance/settings/', { sibling_order: settings.sibling_order, sibling_stacks: settings.sibling_stacks }); toast.success('Saved'); await load() } catch (e) { toast.error(errMsg(e)) }
}

// re-apply
const changed = computed(() => (data.value?.families || []).flatMap((f: any) => f.members).filter((m: any) => m.invoice && m.invoice.can_update && Number(m.invoice.sibling_discount) !== Number(m.invoice.would_be)))
async function reapply() {
  if (!term.value) return toast.error('Choose a term first.')
  if (!confirm('Update the sibling discount on this term\'s unpaid bills to match the rules?')) return
  try {
    const r = (await api.post('/billing/siblings/', { term: term.value })).data
    toast.success(r.changed.length ? `${r.changed.length} bill(s) updated` : 'All bills were already right')
    await load(); emit('changed')
  } catch (e) { toast.error(errMsg(e)) }
}

// family links
const link = reactive<any>({ student: '', name: '', family_code: '', exclude: false, note: '', siblings: [] as any[] })
const found = ref<any[]>([]); const sq = ref('')
let timer: any = null
watch(sq, v => { clearTimeout(timer); if (v.trim().length < 2) { found.value = []; return } timer = setTimeout(async () => { found.value = rows((await api.get('/students/', { params: { search: v.trim(), page_size: 8 } })).data) }, 250) })
async function pick(s: any) {
  found.value = []; sq.value = ''
  const r = (await api.get('/billing/siblings/link/', { params: { student: s.id } })).data
  Object.assign(link, { student: s.id, name: s.full_name, family_code: r.family_code, exclude: r.exclude, note: r.note, siblings: r.siblings })
}
async function saveLink() {
  try { await api.post('/billing/siblings/link/', { student: link.student, family_code: link.family_code, exclude: link.exclude, note: link.note }); toast.success('Saved'); await pick({ id: link.student, full_name: link.name }); await load() } catch (e) { toast.error(errMsg(e)) }
}

onMounted(async () => {
  terms.value = rows((await api.get('/terms/')).data)
  term.value = String((terms.value.find((t: any) => t.is_current) || terms.value[0] || {}).id || '')
  await load()
})
</script>

<template>
  <div class="st">
    <section class="ui-card pad">
      <div class="head-row">
        <div>
        </div>
      </div>
      <div class="grid2">
        <div>
          <h4>Rules</h4>
          <table>
            <thead><tr><th>Child</th><th>Discount</th><th>On</th><th>On?</th><th></th></tr></thead>
            <tbody>
              <tr v-for="r in data?.rules || []" :key="r.id">
                <td>{{ r.child_number }}{{ r.child_number === 2 ? 'nd' : r.child_number === 3 ? 'rd' : 'th' }} child and later</td>
                <td><div class="inl"><input class="ui-input xs" v-model="r.value" inputmode="decimal" :disabled="!isAdmin" />
                  <select class="ui-input xs" v-model="r.kind" :disabled="!isAdmin"><option value="percent">%</option><option value="fixed">GHS</option></select></div></td>
                <td><select class="ui-input xs" v-model="r.applies_to" :disabled="!isAdmin"><option value="all">Whole bill</option><option value="tuition">Tuition only</option></select></td>
                <td><input type="checkbox" v-model="r.is_active" :disabled="!isAdmin" /></td>
                <td><div v-if="isAdmin" class="acts"><button class="pill" @click="saveRule(r)">Save</button><button class="pill danger" @click="delRule(r)">Delete</button></div></td>
              </tr>
              <tr v-if="!(data?.rules || []).length"><td colspan="5" class="muted">No rules yet, so no sibling discount is given.</td></tr>
            </tbody>
          </table>
          <div v-if="isAdmin" class="addrow">
            <input class="ui-input" v-model="rule.child_number" placeholder="Child no. (2, 3...)" inputmode="numeric" />
            <input class="ui-input" v-model="rule.value" placeholder="Discount" inputmode="decimal" />
            <select class="ui-input" v-model="rule.kind"><option value="percent">Percent</option><option value="fixed">Fixed GHS</option></select>
            <select class="ui-input" v-model="rule.applies_to"><option value="all">Whole bill</option><option value="tuition">Tuition only</option></select>
            <button class="ui-btn ui-btn-primary" @click="addRule">Add rule</button>
          </div>
        </div>
        <div>
          <h4>Who counts as the first child</h4>
          <label class="chk"><input type="radio" value="eldest" v-model="settings.sibling_order" :disabled="!isAdmin" /> The eldest pays full fees</label>
          <label class="chk"><input type="radio" value="highest_fee" v-model="settings.sibling_order" :disabled="!isAdmin" /> The child with the highest fees pays full fees</label>
          <label class="chk mt"><input type="checkbox" v-model="settings.sibling_stacks" :disabled="!isAdmin" /> Give it on top of scholarships and other discounts (when off, the child gets whichever is bigger)</label>
          <button v-if="isAdmin" class="pill mt" @click="saveSettings">Save</button>
          <p v-else class="ui-hint">Only the head or an administrator can change the rules.</p>
        </div>
      </div>
    </section>

    <section class="ui-card pad mt">
      <div class="head-row">
        <h3 class="ui-h2">Families <small v-if="data" class="muted">{{ data.families.length }} families, {{ data.students_in_families }} pupils</small></h3>
        <div class="row">
          <input class="ui-input" v-model="q" placeholder="Search a name" @keyup.enter="load" />
          <select class="pill" v-model="term" @change="load"><option value="">No term</option><option v-for="t in terms" :key="t.id" :value="String(t.id)">{{ termName(t) }}</option></select>
          <button class="pill" @click="load">Refresh</button>
          <button v-if="term" class="ui-btn ui-btn-primary" :disabled="!changed.length" @click="reapply">Update {{ changed.length }} bill(s)</button>
        </div>
      </div>
      <div v-if="busy" class="muted">Loading…</div>
      <div v-else-if="!data?.families.length" class="muted">No brothers and sisters found. Add guardians' phone numbers to students, or give siblings the same family code below.</div>
      <div v-else class="fams">
        <div v-for="f in data.families" :key="f.key" class="fam">
          <table>
            <thead><tr><th>#</th><th>Pupil</th><th>Class</th><th>Born</th><th>Discount</th><th v-if="term">Bill</th><th v-if="term" class="r">Sibling discount</th></tr></thead>
            <tbody>
              <tr v-for="m in f.members" :key="m.id">
                <td>{{ m.position }}</td>
                <td>{{ m.name }}<small>{{ m.admission_no }}<template v-if="m.family_code"> · code {{ m.family_code }}</template></small></td>
                <td>{{ m.class_name }}</td>
                <td>{{ m.date_of_birth ? fmtDate(m.date_of_birth) : '' }}</td>
                <td>{{ m.position === 1 ? 'Full fees' : (m.rule || 'No rule') }}</td>
                <td v-if="term">{{ m.invoice ? m.invoice.number : 'Not billed' }}</td>
                <td v-if="term" class="r"><template v-if="m.invoice">{{ ghs(m.invoice.sibling_discount) }}<small v-if="Number(m.invoice.sibling_discount) !== Number(m.invoice.would_be)" class="warn">rules say {{ ghs(m.invoice.would_be) }}{{ m.invoice.can_update ? '' : ' (bill paid or closed)' }}</small></template></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <section class="ui-card pad mt narrow">
      <h3 class="ui-h2">Family code or leave out a pupil</h3>
      <div class="search">
        <input class="ui-input" v-model="sq" placeholder="Find a pupil by name or admission number" />
        <div v-if="found.length" class="drop"><button v-for="s in found" :key="s.id" @click="pick(s)">{{ s.full_name }} <small>{{ s.admission_no }}</small></button></div>
      </div>
      <div v-if="link.student" class="linkform">
        <b>{{ link.name }}</b>
        <p v-if="link.siblings.length" class="ui-hint">Family now: {{ link.siblings.map((x: any) => `${x.position}. ${x.name}`).join(', ') }}</p>
        <p v-else class="ui-hint">No siblings found for this pupil yet.</p>
        <div class="ui-field"><label class="ui-label">Family code</label><input class="ui-input" v-model="link.family_code" :disabled="!isAdmin" maxlength="30" /></div>
        <label class="chk"><input type="checkbox" v-model="link.exclude" :disabled="!isAdmin" /> Leave this pupil out of sibling discounts</label>
        <div class="ui-field"><label class="ui-label">Note</label><input class="ui-input" v-model="link.note" :disabled="!isAdmin" maxlength="160" /></div>
        <button v-if="isAdmin" class="ui-btn ui-btn-primary" @click="saveLink">Save</button>
      </div>
      <div v-if="data?.excluded?.length" class="mt"><h4>Left out</h4><ul><li v-for="x in data.excluded" :key="x.id">{{ x.name }} <small class="muted">{{ x.admission_no }} {{ x.note }}</small></li></ul></div>
    </section>
  </div>
</template>

<style scoped>
.pad { padding:16px 18px; } .mt { margin-top:14px; } .narrow { max-width:720px; }
.row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
.head-row { display:flex; flex-wrap:wrap; gap:10px; justify-content:space-between; align-items:center; margin-bottom:8px; }
.grid2 { display:grid; grid-template-columns:repeat(auto-fit, minmax(440px, 1fr)); gap:24px; margin-top:8px; }
h4 { margin:0 0 6px; color:var(--nis-navy); font-size:13px; text-transform:uppercase; letter-spacing:.05em; }
table { width:100%; border-collapse:collapse; font-size:13px; }
th, td { padding:6px 8px; border-bottom:1px solid var(--nis-line); text-align:left; vertical-align:top; }
thead th { background:var(--nis-surface-2, #f5f7fb); color:var(--nis-navy); font-weight:700; font-size:12px; }
td small { display:block; color:var(--nis-muted); font-size:11px; } td small.warn { color:#b45309; }
.r { text-align:right !important; white-space:nowrap; }
.ui-input.xs { width:76px; min-width:0; height:32px; padding:0 6px; }
.inl { display:flex; gap:6px; } .acts { display:flex; flex-wrap:wrap; gap:6px; justify-content:flex-end; }
.addrow { display:grid; grid-template-columns:repeat(auto-fit, minmax(110px, 1fr)); gap:8px; margin-top:10px; }
.chk { display:flex; gap:8px; align-items:center; font-size:13px; margin:6px 0; }
.muted { color:var(--nis-muted); font-weight:500; font-size:13px; }
.fams { display:grid; gap:12px; } .fam { border:1px solid var(--nis-line); border-radius:12px; overflow:hidden; }
.search { position:relative; max-width:420px; } .drop { position:absolute; z-index:5; left:0; right:0; background:#fff; border:1px solid var(--nis-line-2); border-radius:10px; box-shadow:0 8px 20px rgba(0,0,0,.08); }
.drop button { display:block; width:100%; text-align:left; border:0; background:none; padding:8px 12px; font:inherit; cursor:pointer; } .drop button:hover { background:var(--nis-surface-2, #f5f7fb); }
.linkform { margin-top:12px; padding:12px; border:1px dashed var(--nis-line-2); border-radius:12px; }
.danger { color:#b91c1c; }
.pill { height:36px; padding:0 12px; border-radius:12px; border:1.5px solid var(--nis-line-2); background:#fff; font:inherit; font-size:13px; font-weight:600; color:var(--nis-ink-2); cursor:pointer; display:inline-flex; align-items:center; gap:6px; } select.pill { padding-right:30px; appearance:auto; }
</style>
