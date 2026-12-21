<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { api } from '@/lib/api'
import { today } from '@/lib/format'
import { useToast, errMsg } from '@/lib/toast'

const props = defineProps<{ classes: any[]; students: any[] }>()
const emit = defineEmits<{ (e: 'saved', s: any): void; (e: 'open', id: number): void }>()
const toast = useToast()

const regions = ['Ahafo', 'Ashanti', 'Bono', 'Bono East', 'Central', 'Eastern', 'Greater Accra', 'North East', 'Northern', 'Oti',
  'Savannah', 'Upper East', 'Upper West', 'Volta', 'Western', 'Western North', 'Outside Ghana']
const blankGuardian = (rel = 'mother', primary = true) => ({ name: '', relationship: rel, phone: '', email: '', occupation: '', address: '', is_primary: primary })
const blank = () => ({
  full_name: '', gender: 'F', date_of_birth: '', school_class: '' as any, admission_no: '', admission_date: today(), stage: 'enrolled',
  fee_category: 'Standard', blood_group: '', allergies: '', medical_conditions: '',
  home_address: '', hometown: '', region: '', nationality: 'Ghanaian', religion: '', previous_school: '', ghana_card_no: '', nhis_no: '',
  emergency_contact_name: '', emergency_contact_phone: '', emergency_contact_relation: '', notes: '',
})
const form = reactive<any>(blank())
const g1 = reactive<any>(blankGuardian('mother', true))
const g2 = reactive<any>(blankGuardian('father', false))
const second = ref(false)
const photo = ref<File | null>(null); const photoPreview = ref('')
const saving = ref(false); const done = ref<any>(null)
const errors = reactive<Record<string, string>>({})

function pickPhoto(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0] || null
  if (photoPreview.value) URL.revokeObjectURL(photoPreview.value)
  photo.value = f; photoPreview.value = f ? URL.createObjectURL(f) : ''
}

/** Pupils already on file with the same name: shown so a duplicate is caught before saving. */
const lookalikes = computed(() => {
  const n = form.full_name.toLowerCase().split(/\s+/).filter(Boolean).join(' ')
  if (n.length < 4) return []
  return props.students.filter(s => s.full_name.toLowerCase().split(/\s+/).join(' ') === n).slice(0, 3)
})
const admTaken = computed(() => !!form.admission_no.trim() && props.students.some(s => s.admission_no.toUpperCase() === form.admission_no.trim().toUpperCase()))
const phoneOk = (p: string) => !p.trim() || /^\+?\d{9,15}$/.test(p.replace(/[\s\-().]/g, ''))
const emailOk = (m: string) => !m.trim() || /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(m.trim())

function validate() {
  for (const k of Object.keys(errors)) delete errors[k]
  if (form.full_name.trim().length < 2) errors.full_name = "Enter the pupil's full name."
  if (!form.school_class) errors.school_class = 'Choose a class.'
  if (form.date_of_birth) {
    const y = Number(form.date_of_birth.slice(0, 4)); const now = new Date().getFullYear()
    if (y < now - 30 || y > now) errors.date_of_birth = 'That date of birth is not a believable pupil age.'
  }
  if (admTaken.value) errors.admission_no = 'That admission number is already used.'
  if (form.ghana_card_no && !/^GHA-\d{9}-\d$/i.test(form.ghana_card_no.trim())) errors.ghana_card_no = 'A Ghana Card number looks like GHA-123456789-0.'
  if (!g1.name.trim()) errors.g1name = 'Enter the primary guardian, so SMS and the parent portal work.'
  if (!phoneOk(g1.phone)) errors.g1phone = 'Digits only, e.g. 0241234567.'
  if (!emailOk(g1.email)) errors.g1email = 'That email does not look right.'
  if (second.value && (g2.phone || g2.email) && !g2.name.trim()) errors.g2name = 'Enter the second guardian’s name.'
  if (second.value && !phoneOk(g2.phone)) errors.g2phone = 'Digits only, e.g. 0241234567.'
  if (!phoneOk(form.emergency_contact_phone)) errors.emergency = 'Digits only, e.g. 0241234567.'
  return Object.keys(errors).length === 0
}

async function save() {
  if (saving.value) return
  if (!validate()) { toast.error(Object.values(errors)[0]); return }
  saving.value = true
  try {
    const payload: any = { ...form, admission_no: form.admission_no.trim() || undefined, date_of_birth: form.date_of_birth || null,
      ghana_card_no: form.ghana_card_no.trim().toUpperCase(), school_class: Number(form.school_class) }
    const { data } = await api.post('/students/', payload)
    const clean = (g: any) => ({ ...g, phone: g.phone.replace(/[\s\-().]/g, ''), student: data.id })
    await api.post('/guardians/', clean(g1))
    if (second.value && g2.name.trim()) await api.post('/guardians/', { ...clean(g2), is_primary: false })
    if (photo.value) {
      try { const fd = new FormData(); fd.append('photo', photo.value); await api.post(`/students/${data.id}/photo/`, fd) }
      catch (e) { toast.error(errMsg(e, 'The pupil was saved, but the photograph could not be. Add it from the record.')) }
    }
    done.value = data
    toast.success(`${data.full_name} added (${data.admission_no}).`)
    emit('saved', data)
  } catch (e) { toast.error(errMsg(e, 'Could not save the pupil.')) } finally { saving.value = false }
}
function another() {
  const keepClass = form.school_class
  Object.assign(form, blank(), { school_class: keepClass }); Object.assign(g1, blankGuardian('mother', true)); Object.assign(g2, blankGuardian('father', false))
  second.value = false; photo.value = null; if (photoPreview.value) URL.revokeObjectURL(photoPreview.value); photoPreview.value = ''
  done.value = null; window.scrollTo({ top: 0 })
}
const className = (id: any) => props.classes.find(c => String(c.id) === String(id))?.name || ''
</script>

<template>
  <div v-if="done" class="ui-card done">
    <i class="fa-solid fa-circle-check"></i>
    <div>
      <h3>{{ done.full_name }} is on the roll</h3>
      <p class="sub">Admission no. <b>{{ done.admission_no }}</b> · {{ className(done.school_class) || 'No class' }}</p>
      <div class="row">
        <button class="ui-btn ui-btn-primary" @click="another"><i class="fa-solid fa-user-plus"></i> Add another pupil</button>
        <button class="ui-btn ui-btn-ghost" @click="emit('open', done.id)"><i class="fa-regular fa-id-badge"></i> Open the record</button>
      </div>
    </div>
  </div>

  <form v-else class="add" @submit.prevent="save">
    <section class="ui-card blk">
      <h3 class="h">Pupil</h3>
      <div class="pupil">
        <div class="photo">
          <label class="ph" :class="{ has: photoPreview }">
            <img v-if="photoPreview" :src="photoPreview" alt="" />
            <span v-else><i class="fa-solid fa-camera"></i><small>Photograph<br />optional</small></span>
            <input type="file" accept="image/*" hidden @change="pickPhoto" />
          </label>
        </div>
        <div class="grid g3">
        <div class="ui-field s4"><label class="ui-label">Full name <em>*</em></label><input class="ui-input" :class="{ bad: errors.full_name }" v-model="form.full_name" placeholder="e.g. Ama Serwaa Mensah" autofocus /><small v-if="errors.full_name" class="ui-err">{{ errors.full_name }}</small>
          <div v-if="lookalikes.length" class="ui-alert ui-alert-warning look"><span>Already on file: <template v-for="(s, i) in lookalikes" :key="s.id">{{ i ? '; ' : '' }}<button type="button" class="ui-btn-link" @click="emit('open', s.id)">{{ s.full_name }} ({{ s.admission_no }}, {{ s.class_name || 'no class' }})</button></template>. Check this is not the same pupil.</span></div>
        </div>
        <div class="ui-field"><label class="ui-label">Sex <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" v-model="form.gender"><option value="F">Female</option><option value="M">Male</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Date of birth</label><input class="ui-input" type="date" v-model="form.date_of_birth" :max="today()" /><small v-if="errors.date_of_birth" class="ui-err">{{ errors.date_of_birth }}</small></div>
        <div class="ui-field"><label class="ui-label">Nationality</label><input class="ui-input" v-model="form.nationality" /></div>
        <div class="ui-field"><label class="ui-label">Religion</label><input class="ui-input" v-model="form.religion" /></div>
        </div>
      </div>
    </section>

    <section class="ui-card blk">
      <h3 class="h">Class and admission</h3>
      <div class="grid">
        <div class="ui-field s2"><label class="ui-label">Class <em>*</em></label><div class="ui-select-wrap"><select class="ui-select" :class="{ bad: errors.school_class }" v-model="form.school_class"><option value="">Select</option><option v-for="c in classes" :key="c.id" :value="String(c.id)">{{ c.name }}</option></select></div><small v-if="errors.school_class" class="ui-err">{{ errors.school_class }}</small></div>
        <div class="ui-field"><label class="ui-label">Stage</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.stage"><option value="enrolled">Enrolled</option><option value="admitted">Admitted</option><option value="applied">Applied</option><option value="enquiry">Enquiry</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Admission date</label><input class="ui-input" type="date" v-model="form.admission_date" /></div>
        <div class="ui-field"><label class="ui-label">Admission no. <span class="ui-opt">optional</span></label><input class="ui-input" v-model="form.admission_no" placeholder="Next number" /><small v-if="admTaken" class="ui-err">That number is already used.</small></div>
        <div class="ui-field"><label class="ui-label">Fee category</label><input class="ui-input" v-model="form.fee_category" /></div>
        <div class="ui-field s2"><label class="ui-label">Previous school</label><input class="ui-input" v-model="form.previous_school" /></div>
      </div>
    </section>

    <section class="ui-card blk">
      <h3 class="h">Guardians</h3>
      <div class="grid">
        <div class="ui-field s2"><label class="ui-label">Primary guardian <em>*</em></label><input class="ui-input" :class="{ bad: errors.g1name }" v-model="g1.name" placeholder="e.g. Mrs. Akosua Mensah" /><small v-if="errors.g1name" class="ui-err">{{ errors.g1name }}</small></div>
        <div class="ui-field"><label class="ui-label">Relationship</label><div class="ui-select-wrap"><select class="ui-select" v-model="g1.relationship"><option value="mother">Mother</option><option value="father">Father</option><option value="guardian">Guardian</option><option value="other">Other</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Phone</label><input class="ui-input" v-model="g1.phone" placeholder="024 123 4567" inputmode="tel" /><small v-if="errors.g1phone" class="ui-err">{{ errors.g1phone }}</small></div>
        <div class="ui-field"><label class="ui-label">Email <span class="ui-opt">optional</span></label><input class="ui-input" type="email" v-model="g1.email" /><small v-if="errors.g1email" class="ui-err">{{ errors.g1email }}</small></div>
        <div class="ui-field"><label class="ui-label">Occupation <span class="ui-opt">optional</span></label><input class="ui-input" v-model="g1.occupation" /></div>
      </div>
      <template v-if="second">
        <div class="grid mt">
          <div class="ui-field s2"><label class="ui-label">Second guardian</label><input class="ui-input" v-model="g2.name" /><small v-if="errors.g2name" class="ui-err">{{ errors.g2name }}</small></div>
          <div class="ui-field"><label class="ui-label">Relationship</label><div class="ui-select-wrap"><select class="ui-select" v-model="g2.relationship"><option value="mother">Mother</option><option value="father">Father</option><option value="guardian">Guardian</option><option value="other">Other</option></select></div></div>
          <div class="ui-field"><label class="ui-label">Phone</label><input class="ui-input" v-model="g2.phone" inputmode="tel" /><small v-if="errors.g2phone" class="ui-err">{{ errors.g2phone }}</small></div>
          <div class="ui-field"><label class="ui-label">Email <span class="ui-opt">optional</span></label><input class="ui-input" type="email" v-model="g2.email" /></div>
          <div class="ui-field"><label class="ui-label">Occupation <span class="ui-opt">optional</span></label><input class="ui-input" v-model="g2.occupation" /></div>
        </div>
        <button type="button" class="ui-btn-link" @click="second = false; Object.assign(g2, blankGuardian('father', false))">Remove second guardian</button>
      </template>
      <button v-else type="button" class="ui-btn ui-btn-ghost sm" @click="second = true"><i class="fa-solid fa-plus"></i> Add a second guardian</button>
    </section>

    <section class="ui-card blk">
      <h3 class="h">Home and identity</h3>
      <div class="grid">
        <div class="ui-field s4"><label class="ui-label">Home address</label><input class="ui-input" v-model="form.home_address" placeholder="House no., street, area, town or GPS address" /></div>
        <div class="ui-field"><label class="ui-label">Hometown</label><input class="ui-input" v-model="form.hometown" /></div>
        <div class="ui-field"><label class="ui-label">Region</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.region"><option value="">—</option><option v-for="r in regions" :key="r" :value="r">{{ r }}</option></select></div></div>
        <div class="ui-field"><label class="ui-label">Ghana Card no.</label><input class="ui-input" v-model="form.ghana_card_no" placeholder="GHA-123456789-0" /><small v-if="errors.ghana_card_no" class="ui-err">{{ errors.ghana_card_no }}</small></div>
        <div class="ui-field"><label class="ui-label">NHIS no.</label><input class="ui-input" v-model="form.nhis_no" /></div>
      </div>
    </section>

    <section class="ui-card blk">
      <h3 class="h">Health and emergency</h3>
      <div class="grid">
        <div class="ui-field"><label class="ui-label">Blood group</label><div class="ui-select-wrap"><select class="ui-select" v-model="form.blood_group"><option value="">—</option><option v-for="b in ['O+','O-','A+','A-','B+','B-','AB+','AB-']" :key="b">{{ b }}</option></select></div></div>
        <div class="ui-field s3"><label class="ui-label">Allergies</label><input class="ui-input" v-model="form.allergies" placeholder="e.g. groundnuts, penicillin" /></div>
        <div class="ui-field s4"><label class="ui-label">Medical conditions</label><input class="ui-input" v-model="form.medical_conditions" placeholder="e.g. asthma, sickle cell" /></div>
        <div class="ui-field s2"><label class="ui-label">Emergency contact <span class="ui-opt">if not a guardian</span></label><input class="ui-input" v-model="form.emergency_contact_name" /></div>
        <div class="ui-field"><label class="ui-label">Phone</label><input class="ui-input" v-model="form.emergency_contact_phone" inputmode="tel" /><small v-if="errors.emergency" class="ui-err">{{ errors.emergency }}</small></div>
        <div class="ui-field"><label class="ui-label">Relationship</label><input class="ui-input" v-model="form.emergency_contact_relation" placeholder="e.g. Aunt" /></div>
        <div class="ui-field s4"><label class="ui-label">Notes</label><textarea class="ui-input ta" rows="3" v-model="form.notes"></textarea></div>
      </div>
    </section>

    <div class="bar">
      <span class="ui-hint"><em>*</em> required. Everything else can be added later from the pupil's record.</span>
      <button type="submit" class="ui-btn ui-btn-primary" :disabled="saving"><span v-if="saving" class="ui-spin"></span><template v-else><i class="fa-solid fa-user-plus"></i> Save pupil</template></button>
    </div>
  </form>
</template>

<style scoped>
.add { max-width:980px; }
.blk { padding:20px 22px; margin-bottom:16px; }
.h { font-size:15px; font-weight:800; color:var(--nis-navy); margin:0 0 12px; }
.grid { display:grid; grid-template-columns:repeat(4, 1fr); gap:14px; }
.s2 { grid-column:span 2; } .s3 { grid-column:span 3; } .s4 { grid-column:1 / -1; }
.mt { margin-top:14px; padding-top:14px; border-top:1px dashed var(--nis-line); }
.pupil { display:flex; gap:20px; align-items:flex-start; } .pupil .grid { flex:1; }
.g3 { grid-template-columns:repeat(3, 1fr); }
.photo { flex:none; width:120px; }
.ph { display:grid; place-items:center; width:100%; max-width:120px; aspect-ratio:3/4; border:1.5px dashed var(--nis-line-2, #c9d2e3); border-radius:12px; cursor:pointer; color:var(--nis-muted); text-align:center; overflow:hidden; }
.ph:hover { border-color:var(--nis-royal); color:var(--nis-royal); }
.ph i { font-size:20px; display:block; margin-bottom:4px; } .ph small { font-size:11px; line-height:1.3; }
.ph img { width:100%; height:100%; object-fit:cover; }
.look { margin-top:8px; font-size:12.5px; }
.bad { border-color:var(--nis-danger) !important; }
.ta { height:auto; padding:8px 12px; }
.bar { display:flex; justify-content:space-between; align-items:center; gap:12px; max-width:980px; position:sticky; bottom:0; background:var(--nis-bg, #f6f8fc); padding:12px 0; }
.ui-btn.sm { height:32px; padding:0 12px; font-size:12.5px; margin-top:12px; }
.ui-btn-link { margin-top:10px; }
.done { display:flex; gap:18px; align-items:flex-start; padding:26px; max-width:720px; }
.done > i { font-size:34px; color:#1f7a4d; }
.done h3 { font-size:18px; font-weight:800; color:var(--nis-navy); margin:0 0 4px; }
.done .row { display:flex; gap:10px; margin-top:16px; flex-wrap:wrap; }
.sub { color:var(--nis-muted); font-size:13.5px; }
em { color:var(--nis-danger); font-style:normal; }
@media (max-width: 760px) { .grid { grid-template-columns:1fr 1fr; } .s3, .s4 { grid-column:1 / -1; } .pupil { flex-direction:column; } .g3 { grid-template-columns:1fr 1fr; } }
</style>
