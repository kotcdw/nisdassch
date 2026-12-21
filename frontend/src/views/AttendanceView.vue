<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api } from '@/lib/api'
import { rows, today, initials, fmtDate } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'

const toast = useToast()
const classes = ref<any[]>([]); const summary = ref<any>(null)
const cls = ref<string>(''); const date = ref(today())
const reg = ref<any>(null); const loading = ref(false); const saving = ref(false); const loadError = ref('')
const todayVal = today()

async function loadSummary() { try { const { data } = await api.get('/attendance/summary/?days=30'); summary.value = data } catch {} }
// Intelligence: when the viewed date is today and some class already has a register
// taken, jump to that class automatically.
function todayTakenClassId() {
  const c = (summary.value?.classes || []).find((c: any) => c.taken_today)
  return c ? String(c.id) : ''
}
async function loadRegister() {
  if (!cls.value) return
  loading.value = true
  try { const { data } = await api.get('/attendance/register/', { params: { school_class: cls.value, date: date.value } }); reg.value = data }
  catch (e) { toast.error(errMsg(e, 'Could not load the register.')) } finally { loading.value = false }
}
onMounted(async () => {
  try {
    classes.value = rows((await api.get('/classes/?page_size=200')).data)
    await loadSummary()
    cls.value = String(classes.value[0]?.id || '')
    // If today already has a taken register, open that class instead of the first one.
    if (date.value === todayVal) { const t = todayTakenClassId(); if (t) cls.value = t }
  }
  catch (e: any) { loadError.value = e?.response?.status === 403 ? 'Attendance is only available to staff accounts.' : errMsg(e) }
})
watch([cls, date], loadRegister)
watch(date, (d) => { if (d === todayVal) { const t = todayTakenClassId(); if (t && t !== cls.value) cls.value = t } })

const counts = computed(() => { const c = { P: 0, A: 0, L: 0, E: 0, none: 0 }; for (const r of reg.value?.roster || []) (c as any)[r.status || 'none']++; return c })
const unmarked = computed(() => counts.value.none)
function setAll(s: string) { for (const r of reg.value.roster) if (!r.status) r.status = s }
function mark(r: any, s: string) { r.status = r.status === s ? null : s }
async function save() {
  saving.value = true
  try {
    const records = reg.value.roster.filter((r: any) => r.status).map((r: any) => ({ student: r.student, status: r.status, reason: r.reason || '' }))
    const { data } = await api.post('/attendance/register/', { school_class: cls.value, date: date.value, records })
    toast.success(`Register saved · ${data.present_pct}% present`); await Promise.all([loadRegister(), loadSummary()])
  } catch (e) { toast.error(errMsg(e, 'Could not save the register.')) } finally { saving.value = false }
}
const stat = computed(() => { const m: Record<string, any> = {}; for (const c of summary.value?.classes || []) m[String(c.id)] = c; return m })
const cur = computed(() => stat.value[cls.value])
function optLabel(c: any) { const s = stat.value[String(c.id)]; if (!s) return c.name; return `${s.taken_today ? '✓ ' : ''}${c.name} · ${s.rate != null ? s.rate + '%' : '—'}` }
const rateTone = (r: number | null) => r == null ? 'na' : r >= 90 ? 'good' : r >= 75 ? 'ok' : 'bad'
</script>

<template>
  <div>
    <PageHeader eyebrow="Attendance" title="Daily register">
      <input type="date" class="ui-input date" v-model="date" :max="today()" />
    </PageHeader>
    <div v-if="loadError" class="ui-alert ui-alert-danger">{{ loadError }}</div>
    <template v-else>
        <section class="ui-card">
          <header class="rh">
            <div class="ui-select-wrap cls" data-tour="att.class"><select class="ui-select" v-model="cls"><option v-for="c in classes" :key="c.id" :value="String(c.id)">{{ optLabel(c) }}</option></select><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="m6 9 6 6 6-6"/></svg></div>
            <span v-if="cur" class="rate30" :class="rateTone(cur.rate)" data-tour="att.heat" title="Attendance rate over the last 30 days. ✓ in the class list means today's register is taken.">30 days: <b>{{ cur.rate != null ? cur.rate + '%' : '—' }}</b></span>
            <div class="rh-r">
              <span v-if="reg?.taken_by" class="ui-badge ui-badge-green"><i class="fa-solid fa-check"></i> Taken by {{ reg.taken_by }}</span>
              <span v-else-if="reg" class="ui-badge ui-badge-amber">Not yet taken</span>
              <button class="ui-btn ui-btn-ghost sm" data-tour="att.markall" @click="setAll('P')" :disabled="!reg || !unmarked">Mark rest present</button>
            </div>
          </header>
          <div v-if="loading" class="pad ui-hint">Loading roster…</div>
          <div v-else-if="!reg?.roster?.length" class="pad ui-hint">No active students in this class.</div>
          <ul v-else class="roster" data-tour="att.roster">
            <li v-for="r in reg.roster" :key="r.student" :class="r.status ? 's-' + r.status : ''">
              <span class="av" :class="r.gender === 'F' ? 'f' : 'm'">{{ initials(r.full_name) }}</span>
              <div class="who"><b>{{ r.full_name }}</b><small>{{ r.admission_no }}</small></div>
              <input v-if="r.status === 'A' || r.status === 'E'" class="reason" v-model="r.reason" placeholder="Reason (optional)" />
              <div class="marks">
                <button v-for="s in ['P','L','A','E']" :key="s" :class="[s, { on: r.status === s }]" @click="mark(r, s)" :title="{P:'Present',L:'Late',A:'Absent',E:'Excused'}[s]">{{ s }}</button>
              </div>
            </li>
          </ul>
          <footer v-if="reg?.roster?.length" class="rf">
            <span class="ui-hint">{{ unmarked ? `${unmarked} not yet marked` : 'Everyone marked' }} · {{ fmtDate(date) }}</span>
            <button class="ui-btn ui-btn-primary" data-tour="att.save" :disabled="saving" @click="save"><span v-if="saving" class="ui-spin"></span><template v-else><i class="fa-solid fa-floppy-disk"></i> Save register</template></button>
          </footer>
        </section>
    </template>
  </div>
</template>

<style scoped>
.date { width:170px; height:40px; }
.rh { display:flex; align-items:center; gap:12px; padding:14px 16px; border-bottom:1px solid var(--nis-line); flex-wrap:wrap; }
.rh-r { margin-left:auto; }
.rate30 { font-size:13px; color:var(--nis-muted); background:transparent; } .rate30 b { font-variant-numeric:tabular-nums; }
.rate30.good b { color:var(--nis-green); } .rate30.ok b { color:#d97706; } .rate30.bad b { color:var(--nis-danger); }
.cls { width:260px; } .cls .ui-select { height:40px; font-weight:700; color:var(--nis-navy); }
.rh-r { display:flex; gap:10px; align-items:center; } .ui-btn.sm { height:36px; padding:0 14px; font-size:13px; }
.pad { padding:18px 20px; } .sm { font-size:15px; margin-bottom:12px; }
.roster { list-style:none; }
.roster li { display:flex; align-items:center; gap:12px; padding:9px 16px; border-bottom:1px solid var(--nis-line); transition:background .15s; }
.roster li:last-child { border-bottom:0; }
.roster li.s-A { background:#fff7f7; } .roster li.s-E { background:#fffaf0; } .roster li.s-L { background:#fdf8ee; } .roster li.s-P { background:#f5fbf7; }
.av { width:34px; height:34px; border-radius:50%; display:grid; place-items:center; font-size:12px; font-weight:800; flex-shrink:0; }
.av.f { background:#fde7f0; color:#9d174d; } .av.m { background:var(--nis-brand-soft); color:var(--nis-brand); }
.who { display:flex; flex-direction:column; flex:1; min-width:0; } .who b { font-size:14px; } .who small { font-size:12px; color:var(--nis-muted); }
.reason { height:32px; border:1px solid var(--nis-line-2); border-radius:8px; padding:0 10px; font:inherit; font-size:12.5px; width:200px; }
.marks { display:flex; gap:6px; }
.marks button { width:36px; height:36px; border-radius:10px; border:1.5px solid var(--nis-line-2); background:#fff; font-weight:800; font-size:13px; color:var(--nis-muted); cursor:pointer; transition:all .12s; }
.marks button.on.P { background:var(--nis-green); border-color:var(--nis-green); color:#fff; }
.marks button.on.L { background:#d97706; border-color:#d97706; color:#fff; }
.marks button.on.A { background:var(--nis-danger); border-color:var(--nis-danger); color:#fff; }
.marks button.on.E { background:var(--nis-royal); border-color:var(--nis-royal); color:#fff; }
.rf { display:flex; justify-content:space-between; align-items:center; padding:12px 16px; border-top:1px solid var(--nis-line); background:var(--nis-surface-2); border-radius:0 0 16px 16px; }
</style>
