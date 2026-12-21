<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { api } from '@/lib/api'
import { exportDoc } from '@/lib/download'
import { initials } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'
import ExportMenu from '@/components/app/ExportMenu.vue'

const props = defineProps<{ classes: any[]; students: any[]; startClass?: string }>()
const emit = defineEmits<{ (e: 'open', id: number): void }>()
const toast = useToast()

const mode = ref<'class' | 'pick'>('class')
const cls = ref(props.startClass || '')
const q = ref(''); const pickCls = ref('')
const picked = reactive(new Set<number>())
const busy = ref(false)
const MAX = 400

const onRoll = computed(() => props.students.filter(s => s.is_active !== false && !['withdrawn', 'graduated'].includes(s.stage)))
const classPupils = computed(() => cls.value ? onRoll.value.filter(s => String(s.school_class) === cls.value) : [])
const pool = computed(() => {
  const t = q.value.toLowerCase().trim()
  return onRoll.value.filter(s => (!pickCls.value || String(s.school_class) === pickCls.value) &&
    (!t || s.full_name.toLowerCase().includes(t) || s.admission_no.toLowerCase().includes(t))).slice(0, 300)
})
const pickedList = computed(() => props.students.filter(s => picked.has(s.id)))
const target = computed(() => mode.value === 'class' ? classPupils.value : pickedList.value)
const noPhoto = computed(() => target.value.filter(s => !s.has_photo).length)
const noClass = computed(() => target.value.filter(s => !s.school_class).length)
const counts = computed(() => {
  const m: Record<string, number> = {}
  for (const s of onRoll.value) if (s.school_class) m[String(s.school_class)] = (m[String(s.school_class)] || 0) + 1
  return m
})
watch(() => props.startClass, v => { if (v) cls.value = v })

function toggle(id: number) { if (picked.has(id)) picked.delete(id); else if (picked.size < MAX) picked.add(id); else toast.error(`At most ${MAX} cards at a time.`) }
function pickAllShown() { for (const s of pool.value) if (picked.size < MAX) picked.add(s.id) }
const allShownPicked = computed(() => pool.value.length > 0 && pool.value.every(s => picked.has(s.id)))
function clearShown() { for (const s of pool.value) picked.delete(s.id) }

/** What to ask the server for, or an error to show. */
function request(): { params: Record<string, any>; name: string } | null {
  if (mode.value === 'class') {
    if (!cls.value) { toast.error('Choose a class.'); return null }
    if (!classPupils.value.length) { toast.error('No pupils on roll in that class.'); return null }
    return { params: { class: cls.value }, name: `id-cards-${(props.classes.find(c => String(c.id) === cls.value)?.name || 'class').replace(/\s+/g, '-')}` }
  }
  if (!picked.size) { toast.error('Tick the pupils whose cards you want.'); return null }
  return { params: { ids: [...picked].join(',') }, name: 'id-cards' }
}
async function make(format: string) {
  if (busy.value) return
  const r = request(); if (!r) return
  busy.value = true
  try { await exportDoc('/students/id-cards/', format, r.params, r.name) }
  catch (e) { toast.error(errMsg(e, 'The ID cards could not be made.')) } finally { busy.value = false }
}

/* Preview: the real PDF, shown on the page before anything is printed or saved. */
const preview = ref<{ url: string; name: string; count: number; key: string } | null>(null)
const frame = ref<HTMLIFrameElement | null>(null)
const previewing = ref(false)
const selKey = computed(() => mode.value === 'class' ? `c:${cls.value}` : `p:${[...picked].sort((a, b) => a - b).join(',')}`)
const stale = computed(() => !!preview.value && preview.value.key !== selKey.value)
function closePreview() { if (preview.value) URL.revokeObjectURL(preview.value.url); preview.value = null }
async function showPreview() {
  if (previewing.value) return
  const r = request(); if (!r) return
  previewing.value = true
  try {
    const res = await api.get('/students/id-cards/', { params: { ...r.params, file: 'pdf' }, responseType: 'blob' })
    closePreview()
    const url = URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
    preview.value = { url, name: `${r.name}.pdf`, count: target.value.length, key: selKey.value }
    setTimeout(() => document.getElementById('idc-preview')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50)
  } catch (e) { toast.error(errMsg(e, 'The preview could not be made.')) } finally { previewing.value = false }
}
function printPreview() {
  if (!preview.value) return
  try { const w = frame.value?.contentWindow; if (!w) throw new Error(); w.focus(); w.print() }
  catch { window.open(preview.value.url, '_blank') }
}
function savePreview() {
  if (!preview.value) return
  const a = document.createElement('a'); a.href = preview.value.url; a.download = preview.value.name
  document.body.appendChild(a); a.click(); a.remove()
}
onBeforeUnmount(closePreview)
</script>

<template>
  <div class="idc">
    <div class="modes">
      <button :class="{ on: mode === 'class' }" @click="mode = 'class'"><i class="fa-solid fa-people-group"></i><b>A whole class</b><small>Every pupil on roll in one class</small></button>
      <button :class="{ on: mode === 'pick' }" @click="mode = 'pick'"><i class="fa-solid fa-list-check"></i><b>Chosen pupils</b><small>New admissions, lost cards, any mix of classes</small></button>
    </div>

    <div class="cols">
      <section class="ui-card blk">
        <template v-if="mode === 'class'">
          <h3 class="h">Choose a class</h3>
          <div class="clist">
            <button v-for="c in classes" :key="c.id" :class="{ on: cls === String(c.id) }" @click="cls = String(c.id)">
              <span>{{ c.name }}</span><small>{{ counts[String(c.id)] || 0 }} pupils</small>
            </button>
            <p v-if="!classes.length" class="ui-hint">No classes yet.</p>
          </div>
        </template>
        <template v-else>
          <h3 class="h">Tick the pupils</h3>
          <div class="filters">
            <input class="ui-input" v-model="q" placeholder="Search name or admission no." />
            <div class="ui-select-wrap"><select class="ui-select" v-model="pickCls"><option value="">All classes</option><option v-for="c in classes" :key="c.id" :value="String(c.id)">{{ c.name }}</option></select></div>
          </div>
          <div class="allrow">
            <label><input type="checkbox" :checked="allShownPicked" @change="allShownPicked ? clearShown() : pickAllShown()" /> Tick all shown ({{ pool.length }})</label>
            <button v-if="picked.size" class="ui-btn-link" @click="picked.clear()">Clear all ({{ picked.size }})</button>
          </div>
          <div class="plist">
            <label v-for="s in pool" :key="s.id" class="p" :class="{ on: picked.has(s.id) }">
              <input type="checkbox" :checked="picked.has(s.id)" @change="toggle(s.id)" />
              <span class="av" :class="s.gender === 'F' ? 'f' : 'm'">{{ initials(s.full_name) }}</span>
              <span class="nm">{{ s.full_name }}<small>{{ s.admission_no }} · {{ s.class_name || 'no class' }}</small></span>
              <i v-if="!s.has_photo" class="fa-solid fa-camera-slash np" title="No photograph"></i>
            </label>
            <p v-if="!pool.length" class="ui-hint">No pupils match.</p>
          </div>
        </template>
      </section>

      <aside class="ui-card blk side">
        <h3 class="h">Cards to print</h3>
        <div class="big">{{ target.length }}</div>
        <p class="sub">{{ mode === 'class' ? (classes.find(c => String(c.id) === cls)?.name || 'No class chosen') : 'chosen pupils' }}</p>
        <div v-if="noPhoto" class="ui-alert ui-alert-warning">{{ noPhoto }} without a photograph: their cards show initials. Add photographs from each pupil's record.</div>
        <div v-if="noClass" class="ui-alert ui-alert-warning">{{ noClass }} with no class.</div>
        <ul v-if="mode === 'pick' && pickedList.length" class="chips">
          <li v-for="s in pickedList.slice(0, 40)" :key="s.id">{{ s.full_name }}<button title="Remove" @click="picked.delete(s.id)"><i class="fa-solid fa-xmark"></i></button></li>
          <li v-if="pickedList.length > 40" class="more">+{{ pickedList.length - 40 }} more</li>
        </ul>
        <div class="acts">
          <button class="ui-btn ui-btn-primary" :disabled="previewing || !target.length" @click="showPreview"><span v-if="previewing" class="ui-spin"></span><template v-else><i class="fa-regular fa-eye"></i> Preview cards</template></button>
          <ExportMenu label="Print or save" :formats="['print', 'pdf']" :busy="busy" :disabled="!target.length" @pick="make" />
        </div>
      </aside>
    </div>

    <section v-if="preview" id="idc-preview" class="ui-card blk pv">
      <div class="pv-head">
        <div><h3 class="h">Preview · {{ preview.count }} card{{ preview.count === 1 ? '' : 's' }} on {{ Math.max(1, Math.ceil(preview.count / 10)) }} page{{ Math.ceil(preview.count / 10) > 1 ? 's' : '' }}</h3>
          <p class="sub">This is exactly what will print. Check names, photographs and classes, then print or save.</p></div>
        <div class="acts">
          <button class="ui-btn ui-btn-ghost" @click="closePreview"><i class="fa-solid fa-xmark"></i> Close</button>
          <button class="ui-btn ui-btn-ghost" @click="savePreview"><i class="fa-solid fa-download"></i> Save PDF</button>
          <button class="ui-btn ui-btn-primary" @click="printPreview"><i class="fa-solid fa-print"></i> Print</button>
        </div>
      </div>
      <div v-if="stale" class="ui-alert ui-alert-warning"><span>Your choice of pupils has changed since this preview. <button class="ui-btn-link" @click="showPreview">Update the preview</button></span></div>
      <iframe ref="frame" :src="preview.url" title="ID card preview" class="pv-frame"></iframe>
    </section>

    <section v-if="mode === 'class' && classPupils.length" class="ui-card blk">
      <h3 class="h">In {{ classes.find(c => String(c.id) === cls)?.name }}</h3>
      <div class="grid">
        <button v-for="s in classPupils" :key="s.id" class="mini" @click="emit('open', s.id)">
          <span class="av" :class="s.gender === 'F' ? 'f' : 'm'">{{ initials(s.full_name) }}</span>
          <span class="nm">{{ s.full_name }}<small>{{ s.admission_no }}</small></span>
          <i v-if="!s.has_photo" class="fa-solid fa-camera-slash np" title="No photograph"></i>
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.idc { max-width:1100px; }
.modes { display:grid; grid-template-columns:1fr 1fr; gap:12px; margin-bottom:16px; max-width:720px; }
.modes button { display:grid; grid-template-columns:auto 1fr; column-gap:12px; text-align:left; align-items:center; border:1.5px solid var(--nis-line); background:#fff; border-radius:14px; padding:14px 16px; cursor:pointer; }
.modes i { grid-row:span 2; font-size:20px; color:var(--nis-royal); }
.modes b { font-size:14px; color:var(--nis-navy); } .modes small { font-size:12px; color:var(--nis-muted); }
.modes button.on { border-color:var(--nis-navy); box-shadow:0 0 0 1px var(--nis-navy) inset; background:var(--nis-brand-soft); }
.cols { display:grid; grid-template-columns:1fr 320px; gap:16px; align-items:start; }
.blk { padding:20px 22px; margin-bottom:16px; }
.h { font-size:15px; font-weight:800; color:var(--nis-navy); margin:0 0 12px; }
.clist { display:grid; grid-template-columns:repeat(auto-fill, minmax(160px, 1fr)); gap:8px; }
.clist button { text-align:left; border:1px solid var(--nis-line); background:#fff; border-radius:10px; padding:10px 12px; cursor:pointer; }
.clist span { display:block; font-weight:700; color:var(--nis-navy); font-size:13.5px; } .clist small { color:var(--nis-muted); font-size:12px; }
.clist button.on { border-color:var(--nis-navy); background:var(--nis-brand-soft); }
.filters { display:grid; grid-template-columns:1fr 200px; gap:8px; margin-bottom:8px; }
.allrow { display:flex; justify-content:space-between; font-size:13px; margin:6px 2px 8px; } .allrow label { display:flex; gap:8px; align-items:center; }
.plist { max-height:460px; overflow:auto; border:1px solid var(--nis-line); border-radius:10px; }
.p { display:flex; align-items:center; gap:10px; padding:8px 12px; border-bottom:1px solid var(--nis-line); cursor:pointer; font-size:13.5px; }
.p.on { background:var(--nis-brand-soft); }
.av { width:30px; height:30px; border-radius:50%; display:grid; place-items:center; font-size:11px; font-weight:800; flex:none; }
.av.f { background:#fde7f0; color:#9d174d; } .av.m { background:var(--nis-brand-soft); color:var(--nis-brand); }
.nm { flex:1; min-width:0; font-weight:600; } .nm small { display:block; font-weight:400; color:var(--nis-muted); font-size:11.5px; }
.np { color:#b45309; font-size:12px; }
.side { position:sticky; top:12px; }
.big { font-size:40px; font-weight:800; color:var(--nis-navy); line-height:1; }
.sub { color:var(--nis-muted); font-size:13px; margin:4px 0 12px; }
.chips { list-style:none; padding:0; margin:0 0 12px; display:flex; flex-wrap:wrap; gap:6px; max-height:180px; overflow:auto; }
.chips li { font-size:12px; background:var(--nis-surface-2, #eef2f8); border-radius:999px; padding:3px 4px 3px 10px; display:flex; align-items:center; gap:4px; }
.chips button { border:0; background:transparent; cursor:pointer; color:var(--nis-muted); padding:0 4px; } .chips .more { padding-right:10px; }
.ui-alert { font-size:12.5px; margin-bottom:10px; }
.mt { margin-top:12px; }
.acts { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
.pv-head { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; margin-bottom:10px; }
.pv-frame { width:100%; height:78vh; min-height:520px; border:1px solid var(--nis-line); border-radius:10px; background:#525659; }
.grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(220px, 1fr)); gap:8px; }
.mini { display:flex; align-items:center; gap:10px; text-align:left; border:1px solid var(--nis-line); background:#fff; border-radius:10px; padding:8px 10px; cursor:pointer; font-size:13px; }
.mini:hover { border-color:var(--nis-royal); }
@media (max-width: 900px) { .cols { grid-template-columns:1fr; } .side { position:static; } }
</style>
