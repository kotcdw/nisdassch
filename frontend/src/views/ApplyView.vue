<script setup lang="ts">
const props = defineProps<{ embed?: boolean }>()
const emit = defineEmits<{ (e: 'close'): void }>()

/* Draft persistence — keeps the form filled in even if the drawer is closed
   accidentally. Only used in embed mode. Cleared when the application is
   submitted successfully. */
const DRAFT_KEY = 'nisdas:apply:draft:v1'
function saveDraft() {
  if (!props.embed) return
  try {
    const snap: any = { ...form, show_second_guardian: show_second_guardian.value }
    localStorage.setItem(DRAFT_KEY, JSON.stringify(snap))
  } catch {}
}
function restoreDraft() {
  if (!props.embed) return
  try {
    const raw = localStorage.getItem(DRAFT_KEY)
    if (!raw) return
    const data = JSON.parse(raw)
    if (data && typeof data === 'object') {
      const { show_second_guardian: s2, ...rest } = data
      Object.assign(form, rest)
      if (s2) { /* restored below after show_second_guardian is declared */ }
    }
  } catch {}
}
function clearDraft() { try { localStorage.removeItem(DRAFT_KEY) } catch {} }
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '@/lib/api'
import PublicHeader from '@/components/public/PublicHeader.vue'
import UiStepper from '@/components/ui/UiStepper.vue'

/* ───────── state ───────── */
const steps = [
  { label: 'Student', hint: 'Who is applying' },
  { label: 'Parent / guardian', short: 'Guardian', hint: 'How we reach you' },
  { label: 'Review & submit', short: 'Review', hint: 'Check and confirm' },
]
const step = ref(0)
const dir = ref<'fwd' | 'back'>('fwd')
const year = new Date().getFullYear()

const form = reactive({
  // Student
  student_name: '', student_email: '', student_phone: '',
  date_of_birth: '', sex: '',
  current_class: '', desired_class: '',
  previous_school: '',
  address_line1: '', address_line2: '', town_city: '', region: '', ghana_post: '',
  notes: '',
  // Primary guardian
  parent_name: '', relationship: '', phone: '', email: '',
  parent_address_line1: '', parent_town_city: '', parent_region: '',
  // Secondary guardian (optional — toggled by `show_second_guardian`)
  parent2_name: '', parent2_relationship: '', parent2_phone: '', parent2_email: '',
  // Consent + preferences
  consent: false,
  wants_alerts: false,
})
const show_second_guardian = ref(false)
const touched = reactive<Record<string, boolean>>({})
const submitting = ref(false)
const done = ref(false)
const reference = ref('')
const serverError = ref('')
const NOTES_MAX = 400

const classGroups = [
  { label: 'Early Years', options: ['Creche', 'KG 1', 'KG 2'] },
  { label: 'Primary', options: ['Class 1', 'Class 2', 'Class 3', 'Class 4', 'Class 5', 'Class 6'] },
  { label: 'Junior High', options: ['JHS 1', 'JHS 2', 'JHS 3'] },
]
const relationships = ['Mother', 'Father', 'Guardian', 'Grandparent', 'Other relative']
const regions = ['Greater Accra', 'Ashanti', 'Western', 'Central', 'Eastern', 'Volta', 'Oti', 'Northern', 'Savannah', 'North East', 'Upper East', 'Upper West', 'Bono', 'Bono East', 'Ahafo', 'Western North']

/* ───────── validation ───────── */
const phoneDigits = computed(() => form.phone.replace(/\D/g, ''))
const phoneOk = computed(() => {
  const d = phoneDigits.value
  return (d.length === 10 && d.startsWith('0')) || (d.length === 12 && d.startsWith('233')) || (d.length === 9 && !d.startsWith('0'))
})
const phoneE164 = computed(() => {
  const d = phoneDigits.value
  return d.startsWith('233') ? `+${d}` : d.startsWith('0') ? `+233${d.slice(1)}` : `+233${d}`
})
const phonePretty = computed(() => {
  const d = phoneE164.value.replace('+233', '')
  return d.length === 9 ? `0${d.slice(0, 2)} ${d.slice(2, 5)} ${d.slice(5)}` : form.phone
})
const dobOk = computed(() => {
  if (!form.date_of_birth) return true
  const d = new Date(form.date_of_birth); const now = new Date()
  const age = (now.getTime() - d.getTime()) / (365.25 * 24 * 3600 * 1000)
  return !isNaN(d.getTime()) && age >= 1 && age <= 20
})

type Errs = Partial<Record<'student_name' | 'date_of_birth' | 'parent_name' | 'phone' | 'email' | 'consent', string>>
const errors = computed<Errs>(() => {
  const e: Errs = {}
  if (form.student_name.trim().length < 2) e.student_name = "Enter the student's full name."
  if (!dobOk.value) e.date_of_birth = 'Check the date of birth.'
  if (form.parent_name.trim().length < 2) e.parent_name = 'Enter the parent or guardian’s name.'
  if (!phoneOk.value) e.phone = 'Enter a valid phone number.'
  if (form.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email)) e.email = 'That email address doesn’t look right.'
  if (!form.consent) e.consent = 'Please confirm before submitting.'
  return e
})
const show = (k: keyof Errs) => touched[k] && errors.value[k]
const stepFields: (keyof Errs)[][] = [['student_name', 'date_of_birth'], ['parent_name', 'phone', 'email'], ['consent']]
const stepValid = (i: number) => stepFields[i].every(k => !errors.value[k])
const stepsDone = computed(() => [0, 1].filter(i => stepValid(i) && i < step.value))

function focusFirstInvalid() {
  nextTick(() => document.querySelector<HTMLElement>('.is-invalid input, .is-invalid select, .is-invalid [type=checkbox]')?.focus())
}
function next() {
  stepFields[step.value].forEach(k => (touched[k] = true))
  if (!stepValid(step.value)) { focusFirstInvalid(); return }
  dir.value = 'fwd'; step.value++
}
function back() { dir.value = 'back'; step.value-- }
function go(i: number) { if (i <= step.value || stepsDone.value.includes(i)) { dir.value = i > step.value ? 'fwd' : 'back'; step.value = i } }

/* ───────── phone verification (SMS code) ───────── */
const otp = reactive({ sent: false, sending: false, verifying: false, code: '', token: '', verifiedPhone: '', error: '', info: '', devCode: '', cooldown: 0 })
let timer: number | undefined
const verified = computed(() => !!otp.token && otp.verifiedPhone === phoneE164.value)
watch(() => form.phone, () => { if (!verified.value) { otp.sent = false; otp.code = ''; otp.error = '' } })
/* Save on every form change (deep) + when 2nd-guardian toggle flips */
let saveDebounceTimer: any = null
watch([form, show_second_guardian], () => {
  if (saveDebounceTimer) clearTimeout(saveDebounceTimer)
  saveDebounceTimer = setTimeout(saveDraft, 350)
}, { deep: true })
onMounted(() => {
  restoreDraft()
  try {
    const raw = localStorage.getItem(DRAFT_KEY)
    if (raw) {
      const data = JSON.parse(raw)
      if (data?.show_second_guardian) show_second_guardian.value = true
    }
  } catch {}
})
onBeforeUnmount(() => window.clearInterval(timer))

async function sendCode() {
  touched.phone = true
  if (!phoneOk.value) return
  otp.sending = true; otp.error = ''; otp.info = ''; otp.devCode = ''
  try {
    const { data } = await api.post('/public/apply/otp/send/', { phone: phoneE164.value })
    otp.sent = true; otp.code = ''
    otp.info = data.simulated ? 'SMS sending is in test mode — use the code shown below.' : `We sent a 6-digit code to ${phonePretty.value}.`
    if (data.dev_code) otp.devCode = data.dev_code
    otp.cooldown = 30
    window.clearInterval(timer)
    timer = window.setInterval(() => { if (--otp.cooldown <= 0) window.clearInterval(timer) }, 1000)
    nextTick(() => document.querySelector<HTMLInputElement>('#otp')?.focus())
  } catch (e: any) {
    otp.error = e?.response?.data?.detail || 'We could not send the code. Please try again.'
  } finally { otp.sending = false }
}
async function verifyCode() {
  if (otp.code.replace(/\D/g, '').length < 6) { otp.error = 'Enter the 6-digit code.'; return }
  otp.verifying = true; otp.error = ''
  try {
    const { data } = await api.post('/public/apply/otp/verify/', { phone: phoneE164.value, code: otp.code })
    otp.token = data.token; otp.verifiedPhone = data.phone; otp.sent = false; otp.info = ''
  } catch (e: any) {
    otp.error = e?.response?.data?.detail || 'That code did not work.'
  } finally { otp.verifying = false }
}

/* ───────── submit ───────── */
async function submit() {
  touched.consent = true
  if (!stepValid(2)) { focusFirstInvalid(); return }
  submitting.value = true; serverError.value = ''
  try {
    const { data } = await api.post('/public/apply/', {
      student_name: form.student_name.trim(), date_of_birth: form.date_of_birth, sex: form.sex,
      student_email: form.student_email.trim(), student_phone: form.student_phone.trim(),
      current_class: form.current_class, desired_class: form.desired_class,
      previous_school: form.previous_school.trim(),
      address_line1: form.address_line1.trim(), address_line2: form.address_line2.trim(),
      town_city: form.town_city.trim(), region: form.region, ghana_post: form.ghana_post.trim(),
      notes: form.notes.trim(),
      parent_name: form.parent_name.trim(), relationship: form.relationship, phone: phoneE164.value, email: form.email.trim(),
      parent_address_line1: form.parent_address_line1.trim(), parent_town_city: form.parent_town_city.trim(), parent_region: form.parent_region,
      parent2_name: show_second_guardian.value ? form.parent2_name.trim() : '',
      parent2_relationship: show_second_guardian.value ? form.parent2_relationship : '',
      parent2_phone: show_second_guardian.value ? form.parent2_phone.trim() : '',
      parent2_email: show_second_guardian.value ? form.parent2_email.trim() : '',
      phone_token: verified.value ? otp.token : '',
      wants_alerts: form.wants_alerts && verified.value,
    })
    reference.value = data.reference; done.value = true; clearDraft()
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } catch (e: any) {
    const d = e?.response?.data
    serverError.value = d?.detail || (d && typeof d === 'object'
      ? Object.entries(d).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${Array.isArray(v) ? v[0] : v}`).join(' · ')
      : '') || 'We could not submit your application. Please check your connection and try again.'
  } finally { submitting.value = false }
}
function reset() {
  Object.assign(form, { student_name: '', date_of_birth: '', sex: '', desired_class: '', previous_school: '', student_email: '', student_phone: '', current_class: '', notes: '', address_line1: '', address_line2: '', town_city: '', region: '', ghana_post: '', parent_name: '', relationship: '', phone: '', email: '', parent_address_line1: '', parent_town_city: '', parent_region: '', parent2_name: '', parent2_relationship: '', parent2_phone: '', parent2_email: '', consent: false, wants_alerts: false })
  show_second_guardian.value = false
  Object.assign(otp, { sent: false, code: '', token: '', verifiedPhone: '', error: '', info: '', devCode: '' })
  for (const k in touched) touched[k] = false
  done.value = false; reference.value = ''; serverError.value = ''; step.value = 0
}
const fmtDob = computed(() => form.date_of_birth ? new Date(form.date_of_birth).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }) : '—')
</script>

<template>
  <div class="apply-page" :class="{ embed: props.embed }">
    <!-- SUCCESS STATE -->
    <section v-if="done" class="success-wrap">
      <div class="success-card">
        <div class="success-ic"><i class="fa-solid fa-check"></i></div>
        <h1>Application received</h1>
        <p class="lead">We'll be in touch with <b>{{ form.parent_name }}</b> on <b>{{ phonePretty }}</b>. Keep your reference to check progress.</p>
        <div class="ref"><span>Reference</span><strong>{{ reference }}</strong></div>
        <div class="success-actions">
          <RouterLink :to="{ path: '/apply/status', query: { ref: reference } }" class="btn-primary">Track my application</RouterLink>
          <button v-if="props.embed" type="button" class="btn-ghost" @click="emit('close')">Close</button>
          <RouterLink v-else to="/" class="btn-ghost">Return home</RouterLink>
        </div>
        <button type="button" class="link-btn" @click="reset">Submit another application</button>
      </div>
    </section>

    <!-- FLOW -->
    <div v-else class="apply-shell">
      <!-- LEFT: brand panel -->
      <aside v-if="!props.embed" class="brand">
        <div class="brand-top">
          <div class="logo-badge"><i class="fa-solid fa-graduation-cap"></i></div>
          <span class="brand-name">NISDAS</span>
        </div>
        <div class="brand-mid">
          <span class="session">Admissions · {{ year }} / {{ String(year + 1).slice(2) }}</span>
          <h2>Welcome to NISDAS.</h2>
          <p>Take a few minutes to tell us about your child. You'll hear back from the admissions office within two working days.</p>
        </div>
        <div class="brand-bottom">
          <RouterLink to="/apply/status" class="brand-link"><i class="fa-regular fa-circle-check"></i> Already applied? Track it</RouterLink>
          <small>Admissions office · Mon – Fri · 7:00 AM – 4:00 PM</small>
        </div>
      </aside>

      <!-- RIGHT: form -->
      <section class="form-side">
        <!-- step rail (compact horizontal) -->
        <div v-if="!props.embed" class="step-rail">
          <button v-for="(s, i) in steps" :key="i" type="button"
            class="step"
            :class="{ on: step === i, done: stepsDone.includes(i) }"
            :disabled="i > step && !stepsDone.includes(i)"
            @click="go(i)">
            <span class="dot">
              <i v-if="stepsDone.includes(i)" class="fa-solid fa-check"></i>
              <template v-else>{{ i + 1 }}</template>
            </span>
            <span class="lbl">{{ s.short || s.label }}</span>
          </button>
        </div>

        <RouterLink v-if="!props.embed" to="/" class="cancel-up"><i class="fa-solid fa-xmark"></i></RouterLink>

        <div>
          <!-- ── STEP 1: Student ── -->
          <form v-if="step === 0" key="s0" class="pane" @submit.prevent="next" novalidate>
            <div v-if="props.embed" class="embed-step-dots">
              <span class="esd-dot on"></span>
              <span class="esd-dot"></span>
              <span class="esd-dot"></span>
              <span class="esd-label">Step 1 of 3 · Student</span>
            </div>
            <div v-if="props.embed" class="embed-section-head">STUDENT INFORMATION</div>
            <h1>About the student</h1>

            <div class="field" :class="{ bad: show('student_name') }">
              <label for="sname">Full name</label>
              <input id="sname" v-model="form.student_name" @blur="touched.student_name = true" autocomplete="off" placeholder="e.g. Ama Serwaa Mensah" />
              <small v-if="show('student_name')" class="err">{{ errors.student_name }}</small>
            </div>

            <div class="row-2">
              <div class="field" :class="{ bad: show('date_of_birth') }">
                <label for="dob">Date of birth</label>
                <input id="dob" type="date" v-model="form.date_of_birth" @blur="touched.date_of_birth = true" :max="new Date().toISOString().slice(0,10)" />
                <small v-if="show('date_of_birth')" class="err">{{ errors.date_of_birth }}</small>
              </div>
              <div class="field">
                <label>Sex</label>
                <div class="seg">
                  <button type="button" :class="{ on: form.sex === 'Female' }" @click="form.sex = form.sex === 'Female' ? '' : 'Female'">Female</button>
                  <button type="button" :class="{ on: form.sex === 'Male' }" @click="form.sex = form.sex === 'Male' ? '' : 'Male'">Male</button>
                </div>
              </div>
            </div>

            <div class="row-2">
              <div class="field">
                <label for="cls">Desired class</label>
                <div class="sel">
                  <select id="cls" v-model="form.desired_class">
                    <option value="">Not sure yet</option>
                    <optgroup v-for="g in classGroups" :key="g.label" :label="g.label">
                      <option v-for="o in g.options" :key="o">{{ o }}</option>
                    </optgroup>
                  </select>
                  <i class="fa-solid fa-chevron-down"></i>
                </div>
              </div>
              <div class="field">
                <label for="prev">Previous school</label>
                <input id="prev" v-model="form.previous_school" placeholder="e.g. Sunshine Academy, Kumasi" />
              </div>
            </div>

            <div class="row-2">
                <div class="field">
                  <label for="s_email">Student&apos;s email</label>
                  <input id="s_email" v-model="form.student_email" type="email" inputmode="email" autocomplete="email" placeholder="(optional for younger pupils)" />
                </div>
                <div class="field">
                  <label for="s_phone">Student&apos;s phone</label>
                  <input id="s_phone" v-model="form.student_phone" type="tel" inputmode="tel" placeholder="(optional)" />
                </div>
              </div>

              <div class="row-2">
                <div class="field">
                  <label for="cur_cls">Current class</label>
                  <div class="sel">
                    <select id="cur_cls" v-model="form.current_class">
                      <option value="">Not currently in school</option>
                      <optgroup v-for="g in classGroups" :key="g.label" :label="g.label">
                        <option v-for="o in g.options" :key="o">{{ o }}</option>
                      </optgroup>
                    </select>
                    <i class="fa-solid fa-chevron-down"></i>
                  </div>
                </div>
                <div class="field">
                  <label for="gps">GhanaPost GPS</label>
                  <input id="gps" v-model="form.ghana_post" placeholder="e.g. GA-123-4567" maxlength="20" />
                </div>
              </div>

              <div class="field">
                <label for="addr1">Home address</label>
                <input id="addr1" v-model="form.address_line1" placeholder="Address line 1" />
              </div>
              <div class="field">
                <input v-model="form.address_line2" placeholder="Address line 2 (optional)" />
              </div>
              <div class="row-2">
                <div class="field">
                  <input v-model="form.town_city" placeholder="Town / City" />
                </div>
                <div class="field">
                  <div class="sel">
                    <select v-model="form.region">
                      <option value="">Region</option>
                      <option v-for="r in regions" :key="r">{{ r }}</option>
                    </select>
                    <i class="fa-solid fa-chevron-down"></i>
                  </div>
                </div>
              </div>

            <div class="field">
              <label for="notes">Anything else we should know?</label>
              <textarea id="notes" v-model="form.notes" :maxlength="NOTES_MAX" rows="3" placeholder="Siblings at NISDAS · a preferred start date · anything we should be aware of"></textarea>
              <small class="count">{{ form.notes.length }} / {{ NOTES_MAX }}</small>
            </div>

            <div class="nav">
              <RouterLink v-if="!props.embed" to="/" class="btn-ghost">Cancel</RouterLink>
              <button type="submit" class="btn-primary">Continue <i class="fa-solid fa-arrow-right"></i></button>
            </div>
          </form>

          <!-- ── STEP 2: Parent / Guardian ── -->
          <form v-if="step === 1" key="s1" class="pane" @submit.prevent="next" novalidate>
            <div v-if="props.embed" class="embed-step-dots">
              <span class="esd-dot done"></span>
              <span class="esd-dot on"></span>
              <span class="esd-dot"></span>
              <span class="esd-label">Step 2 of 3 · Parent / Guardian</span>
            </div>
            <div v-if="props.embed" class="embed-section-head">PARENT / GUARDIAN INFORMATION</div>
            <h1>About you</h1>

            <div class="row-2 ratio">
              <div class="field" :class="{ bad: show('parent_name') }">
                <label for="pname">Your name</label>
                <input id="pname" v-model="form.parent_name" @blur="touched.parent_name = true" autocomplete="name" placeholder="e.g. Mr. Kwame Mensah" />
                <small v-if="show('parent_name')" class="err">{{ errors.parent_name }}</small>
              </div>
              <div class="field">
                <label for="rel">Relationship</label>
                <div class="sel">
                  <select id="rel" v-model="form.relationship">
                    <option value="">Select</option>
                    <option v-for="r in relationships" :key="r">{{ r }}</option>
                  </select>
                  <i class="fa-solid fa-chevron-down"></i>
                </div>
              </div>
            </div>

            <!-- Phone + SMS verification -->
            <div class="field" :class="{ bad: show('phone') }">
              <label for="phone">Phone number
                <span v-if="verified" class="ok-chip"><i class="fa-solid fa-check"></i> Verified</span>
              </label>
              <div class="phone-row">
                <div class="phone-input">
                  <span class="dial"><span class="flag"><span class="s1"></span><span class="s2"></span><span class="s3"></span></span>+233</span>
                  <input id="phone" v-model="form.phone" @blur="touched.phone = true" type="tel" inputmode="tel" autocomplete="tel" placeholder="024 123 4567" :readonly="verified" />
                </div>
                <button v-if="!verified" type="button" class="btn-send" :disabled="otp.sending || otp.cooldown > 0 || !phoneOk" @click="sendCode">
                  <i v-if="otp.sending" class="fa-solid fa-circle-notch fa-spin"></i>
                  <template v-else-if="otp.cooldown > 0">Resend in {{ otp.cooldown }}s</template>
                  <template v-else>{{ otp.sent ? 'Resend code' : 'Send code' }}</template>
                </button>
                <button v-else type="button" class="btn-ghost sm" @click="otp.token = ''; otp.verifiedPhone = ''">Change</button>
              </div>
              <small v-if="show('phone')" class="err">{{ errors.phone }}</small>

              <Transition name="grow">
                <label v-if="verified" class="alerts-optin">
                  <input type="checkbox" v-model="form.wants_alerts" />
                  <span class="box"><i class="fa-solid fa-check"></i></span>
                  <span class="txt">Send me an SMS when the School posts an urgent or pinned announcement. One tap to opt out.</span>
                </label>
              </Transition>
              <Transition name="grow">
                <div v-if="otp.sent && !verified" class="otp-box">
                  <p>{{ otp.info }}</p>
                  <div class="otp-row">
                    <input id="otp" v-model="otp.code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="••••••" @keyup.enter.prevent="verifyCode" />
                    <button type="button" class="btn-primary sm" :disabled="otp.verifying" @click="verifyCode">
                      <i v-if="otp.verifying" class="fa-solid fa-circle-notch fa-spin"></i>
                      <template v-else>Verify</template>
                    </button>
                    <span v-if="otp.devCode" class="dev-chip">Test code · {{ otp.devCode }}</span>
                  </div>
                  <small v-if="otp.error" class="err">{{ otp.error }}</small>
                </div>
              </Transition>
            </div>

            <div class="field" :class="{ bad: show('email') }">
              <label for="email">Email address</label>
              <input id="email" v-model="form.email" @blur="touched.email = true" type="email" inputmode="email" autocomplete="email" placeholder="you@example.com" />
              <small v-if="show('email')" class="err">{{ errors.email }}</small>
            </div>

            <!-- Guardian's address (optional) -->
            <div class="field">
              <label>Guardian&apos;s address</label>
              <input v-model="form.parent_address_line1" placeholder="Address line 1 (optional — use if different from the pupil&apos;s)" />
            </div>
            <div class="row-2">
              <div class="field">
                <input v-model="form.parent_town_city" placeholder="Town / City" />
              </div>
              <div class="field">
                <div class="sel">
                  <select v-model="form.parent_region">
                    <option value="">Region</option>
                    <option v-for="r in regions" :key="r">{{ r }}</option>
                  </select>
                  <i class="fa-solid fa-chevron-down"></i>
                </div>
              </div>
            </div>

            <!-- Add a second guardian (Cognito-style repeatable group) -->
            <button v-if="!show_second_guardian" type="button" class="add-guardian" @click="show_second_guardian = true">
              <i class="fa-solid fa-plus"></i> Add a second parent / guardian
            </button>
            <section v-else class="g2-block">
              <header class="g2-head">
                <h3>Second parent / guardian</h3>
                <button type="button" class="g2-remove" @click="show_second_guardian = false; form.parent2_name=''; form.parent2_relationship=''; form.parent2_phone=''; form.parent2_email=''">
                  <i class="fa-solid fa-xmark"></i> Remove
                </button>
              </header>
              <div class="row-2 ratio">
                <div class="field">
                  <label for="p2_name">Name</label>
                  <input id="p2_name" v-model="form.parent2_name" placeholder="e.g. Mrs. Ama Serwaa" />
                </div>
                <div class="field">
                  <label for="p2_rel">Relationship</label>
                  <div class="sel">
                    <select id="p2_rel" v-model="form.parent2_relationship">
                      <option value="">Select</option>
                      <option v-for="r in relationships" :key="r">{{ r }}</option>
                    </select>
                    <i class="fa-solid fa-chevron-down"></i>
                  </div>
                </div>
              </div>
              <div class="row-2">
                <div class="field">
                  <label for="p2_phone">Phone</label>
                  <input id="p2_phone" v-model="form.parent2_phone" type="tel" inputmode="tel" placeholder="024 123 4567" />
                </div>
                <div class="field">
                  <label for="p2_email">Email</label>
                  <input id="p2_email" v-model="form.parent2_email" type="email" inputmode="email" placeholder="you@example.com" />
                </div>
              </div>
            </section>

            <div class="nav">
              <button type="button" class="btn-ghost" @click="back"><i class="fa-solid fa-arrow-left"></i> Back</button>
              <button type="submit" class="btn-primary">Review <i class="fa-solid fa-arrow-right"></i></button>
            </div>
          </form>

          <!-- ── STEP 3: Review & submit ── -->
          <form v-if="step === 2" key="s2" class="pane" @submit.prevent="submit" novalidate>
            
            <h1>Quick review</h1>

            <div v-if="!props.embed" class="review">
              <article class="rv">
                <header><h3>Student</h3><button type="button" class="link-btn" @click="go(0)">Edit</button></header>
                <dl>
                  <div><dt>Full name</dt><dd>{{ form.student_name }}</dd></div>
                  <div><dt>Date of birth</dt><dd>{{ fmtDob }}</dd></div>
                  <div><dt>Sex</dt><dd>{{ form.sex || '—' }}</dd></div>
                  <div><dt>Desired class</dt><dd>{{ form.desired_class || 'Not sure yet' }}</dd></div>
                  <div><dt>Previous school</dt><dd>{{ form.previous_school || '—' }}</dd></div>
                  <div v-if="form.notes"><dt>Notes</dt><dd class="wrap">{{ form.notes }}</dd></div>
                </dl>
              </article>
              <article class="rv">
                <header><h3>Guardian</h3><button type="button" class="link-btn" @click="go(1)">Edit</button></header>
                <dl>
                  <div><dt>Name</dt><dd>{{ form.parent_name }}<span v-if="form.relationship" class="muted"> · {{ form.relationship }}</span></dd></div>
                  <div><dt>Phone</dt><dd>{{ phonePretty }} <span v-if="verified" class="ok-chip inline"><i class="fa-solid fa-check"></i></span></dd></div>
                  <div><dt>Email</dt><dd>{{ form.email || '—' }}</dd></div>
                </dl>
              </article>
            </div>

            <div v-if="props.embed" class="embed-step-dots">
              <span class="esd-dot done"></span>
              <span class="esd-dot done"></span>
              <span class="esd-dot on"></span>
              <span class="esd-label">Step 3 of 3 · Confirm &amp; submit</span>
            </div>
            <div v-if="props.embed" class="embed-section-head">CONFIRM &amp; SUBMIT</div>
            <label class="consent" :class="{ bad: show('consent') }">
              <input type="checkbox" v-model="form.consent" @change="touched.consent = true" />
              <span class="box"><i class="fa-solid fa-check"></i></span>
              <span class="txt">I confirm these details are accurate and accept the <RouterLink to="/privacy#children" target="_blank">Privacy notice</RouterLink> and <RouterLink to="/terms#fees" target="_blank">Terms of service</RouterLink>.</span>
            </label>
            <small v-if="show('consent')" class="err consent-err">{{ errors.consent }}</small>

            <Transition name="grow"><p v-if="serverError" class="server-err" role="alert">{{ serverError }}</p></Transition>

            <div class="nav">
              <button type="button" class="btn-ghost" @click="back"><i class="fa-solid fa-arrow-left"></i> Back</button>
              <button type="submit" class="btn-primary" :disabled="submitting">
                <i v-if="submitting" class="fa-solid fa-circle-notch fa-spin"></i>
                <i v-else class="fa-solid fa-paper-plane"></i>
                {{ submitting ? 'Sending…' : 'Submit application' }}
              </button>
            </div>
          </form>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.apply-page { min-height: 100vh; background: #eef2f8; display: flex; }

.apply-shell { flex: 1; display: grid; grid-template-columns: 1fr 1.25fr; min-height: 100vh; }

/* ── Brand side ─────────────────────────────── */
.brand {
  /* Stacked backgrounds: deep navy wash (keeps white text legible) + the
     school cover photo. Order matters — the top layer renders first. */
  background:
    linear-gradient(135deg, rgba(15,23,64,0.88) 0%, rgba(27,47,134,0.80) 55%, rgba(35,64,176,0.72) 100%),
    url('/img/school.jpg') center/cover no-repeat;
  color: #fff;
  padding: 48px 56px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  position: relative;
  overflow: hidden;
}
/* Subtle inner shadow so the photo sinks into the panel edges */
.brand::before {
  content: ''; position: absolute; inset: 0;
  box-shadow: inset 0 0 160px rgba(10,15,45,0.55);
  pointer-events: none; z-index: 0;
}
/* Teal glow bottom-left — warms the dark lower corner */
.brand::after  {
  content: ''; position: absolute; left: -110px; bottom: -110px;
  width: 400px; height: 400px;
  background: radial-gradient(circle, rgba(0,163,138,.32), transparent 70%);
  border-radius: 50%;
  pointer-events: none;
  z-index: 0;
}
/* Everything else in the brand sits above the overlays */
.brand > * { position: relative; z-index: 1; }
.brand-top { display: flex; align-items: center; gap: 12px; position: relative; z-index: 1; }
.logo-badge { width: 44px; height: 44px; border-radius: 13px; background: #fff; color: #1b2f86; display: grid; place-items: center; font-size: 19px; box-shadow: 0 10px 22px rgba(0,0,0,.25); }
.brand-name { font-size: 18px; font-weight: 800; letter-spacing: .5px; }
.brand-mid { position: relative; z-index: 1; max-width: 420px; }
.session { font-size: 11px; font-weight: 800; letter-spacing: 1.6px; text-transform: uppercase; color: #79f3cf; display: block; margin-bottom: 10px; }
.brand-mid h2 { font-size: 36px; font-weight: 800; margin: 0 0 14px; letter-spacing: -0.7px; line-height: 1.1; }
.brand-mid p { font-size: 15px; opacity: .85; line-height: 1.6; margin: 0; }
.brand-bottom { position: relative; z-index: 1; display: flex; flex-direction: column; gap: 10px; }
.brand-link { color: #fff; font-size: 13.5px; text-decoration: none; display: inline-flex; align-items: center; gap: 8px; font-weight: 700; width: fit-content; padding: 10px 14px; border: 1px solid rgba(255,255,255,.22); border-radius: 10px; transition: background .15s, border-color .15s; }
.brand-link:hover { background: rgba(255,255,255,.12); border-color: rgba(255,255,255,.4); }
.brand-bottom small { opacity: .55; font-size: 11.5px; letter-spacing: .4px; text-transform: uppercase; font-weight: 700; }

/* ── Form side ──────────────────────────────── */
.form-side { padding: 44px 56px 36px; display: flex; flex-direction: column; justify-content: center; position: relative; }
.cancel-up { position: absolute; top: 20px; right: 24px; width: 36px; height: 36px; border-radius: 10px; background: #fff; color: var(--nis-muted); display: grid; place-items: center; text-decoration: none; border: 1px solid var(--nis-line); transition: color .15s, border-color .15s; }
.cancel-up:hover { color: var(--nis-navy); border-color: var(--nis-ink-2); }

/* step rail */
.step-rail { display: flex; align-items: center; justify-content: flex-start; gap: 0; margin-bottom: 28px; max-width: 480px; }
.step { background: transparent; border: 0; font: inherit; cursor: pointer; display: flex; align-items: center; gap: 10px; padding: 8px 2px; color: var(--nis-muted); transition: color .15s; position: relative; }
.step:not(:last-child)::after { content: ''; width: 38px; height: 2px; background: #cbd5e1; margin: 0 8px; border-radius: 1px; transition: background .2s; }
.step .dot { width: 28px; height: 28px; border-radius: 50%; background: #e2e8f0; color: var(--nis-muted); font-weight: 800; font-size: 13px; display: grid; place-items: center; transition: background .2s, color .2s, transform .2s; flex-shrink: 0; }
.step .lbl { font-size: 12.5px; font-weight: 700; letter-spacing: .3px; white-space: nowrap; }
.step.on { color: var(--nis-navy); }
.step.on .dot { background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; transform: scale(1.1); box-shadow: 0 6px 14px rgba(27,47,134,.3); }
.step.done .dot { background: #0e7a44; color: #fff; }
.step.done + .step::after,
.step.done::after { background: #0e7a44; }
.step:disabled { cursor: not-allowed; opacity: .55; }

/* pane */
.pane { max-width: 500px; }
.pane h1 { font-size: 26px; font-weight: 800; color: var(--nis-navy); margin: 0 0 22px; letter-spacing: -0.5px; }

.field { margin-bottom: 14px; }
.field label { display: flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 700; color: var(--nis-ink-2); margin-bottom: 6px; text-transform: uppercase; letter-spacing: .5px; }
.field input, .field textarea, .field select { width: 100%; height: 42px; padding: 0 12px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; font: inherit; font-size: 14px; color: var(--nis-ink); background: #fff; transition: border-color .15s, box-shadow .15s; }
.field textarea { height: auto; padding: 10px 12px; resize: vertical; min-height: 72px; line-height: 1.5; }
.field input:focus, .field textarea:focus, .field select:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }
.field input[readonly] { background: #e8f8f0; border-color: #a9d8bf; color: #065f34; font-weight: 600; }
.field.bad input, .field.bad textarea, .field.bad select, .field.bad .phone-input { border-color: #dc2626; }
.field.bad input:focus, .field.bad textarea:focus { outline-color: rgba(220,38,38,.18); }
.err { display: block; color: #c62828; font-size: 11.5px; font-weight: 600; margin-top: 4px; }
.count { display: block; text-align: right; font-size: 11px; color: var(--nis-muted); margin-top: 4px; letter-spacing: .3px; }

.row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.row-2.ratio { grid-template-columns: 1.4fr 1fr; }

/* select wrapper */
.sel { position: relative; }
.sel i { position: absolute; right: 12px; top: 50%; transform: translateY(-50%); color: var(--nis-muted); font-size: 11px; pointer-events: none; }
.sel select { appearance: none; padding-right: 32px; }

/* segmented (sex) */
.seg { display: flex; height: 42px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; overflow: hidden; background: #fff; }
.seg button { flex: 1; font: inherit; font-size: 13px; font-weight: 700; color: var(--nis-ink-2); background: transparent; border: 0; cursor: pointer; transition: background .15s, color .15s; }
.seg button + button { border-left: 1.5px solid var(--nis-line-2); }
.seg button.on { background: #e0e7ff; color: var(--nis-royal); }

/* phone */
.ok-chip { display: inline-flex; align-items: center; gap: 4px; font-size: 10.5px; font-weight: 800; color: #0e7a44; background: #dcfce7; padding: 3px 8px; border-radius: 6px; letter-spacing: .3px; }
.ok-chip.inline { padding: 2px 6px; font-size: 10px; margin-left: 4px; }
.phone-row { display: flex; gap: 8px; }
.phone-input { display: flex; flex: 1; min-width: 0; border: 1.5px solid var(--nis-line-2); border-radius: 10px; overflow: hidden; background: #fff; transition: border-color .15s; }
.phone-input:focus-within { border-color: var(--nis-royal); outline: 2px solid rgba(35,64,176,.2); }
.phone-input .dial { display: flex; align-items: center; gap: 8px; padding: 0 12px; background: #f1f5f9; color: var(--nis-ink-2); font-size: 13.5px; font-weight: 600; border-right: 1.5px solid var(--nis-line-2); white-space: nowrap; }
.phone-input .flag { display: inline-flex; flex-direction: column; width: 18px; height: 12px; border-radius: 2px; overflow: hidden; box-shadow: 0 0 0 1px rgba(0,0,0,.08); }
.phone-input .flag .s1 { background: #ce1126; height: 4px; }
.phone-input .flag .s2 { background: #fcd116; height: 4px; }
.phone-input .flag .s3 { background: #006b3f; height: 4px; }
.phone-input input { border: 0; border-radius: 0; height: 40px; flex: 1; min-width: 0; }
.phone-input input:focus { outline: none; }
.btn-send { height: 42px; padding: 0 16px; border: 0; border-radius: 10px; background: linear-gradient(135deg, #0e7a44, #065f34); color: #fff; font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; box-shadow: 0 6px 14px rgba(14,122,68,.2); white-space: nowrap; }
.btn-send:disabled { opacity: .5; cursor: not-allowed; box-shadow: none; }

.otp-box { margin-top: 10px; padding: 14px 16px; background: #f8fafc; border: 1px dashed var(--nis-line-2); border-radius: 10px; }
.otp-box p { font-size: 12.5px; color: var(--nis-muted); margin: 0 0 10px; }
.otp-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.otp-row input { width: 150px; height: 42px; text-align: center; letter-spacing: 8px; font-size: 18px; font-weight: 800; font-family: ui-monospace, 'SF Mono', Consolas, monospace; border: 1.5px solid var(--nis-line-2); border-radius: 10px; padding: 0 10px; background: #fff; }
.otp-row input:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }
.dev-chip { font-size: 11px; font-weight: 700; color: #b26a00; background: #fef3c7; padding: 4px 8px; border-radius: 6px; }

/* review */
.review { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 18px; }
.rv { background: #f8fafc; border: 1px solid var(--nis-line); border-radius: 12px; padding: 16px 18px; }
.rv header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.rv header h3 { font-size: 14px; font-weight: 800; color: var(--nis-navy); margin: 0; letter-spacing: -.2px; }
.rv dl { margin: 0; display: flex; flex-direction: column; gap: 8px; }
.rv dl > div { display: flex; flex-direction: column; gap: 2px; }
.rv dt { font-size: 10.5px; font-weight: 700; color: var(--nis-muted); text-transform: uppercase; letter-spacing: .5px; }
.rv dd { font-size: 13.5px; color: var(--nis-ink); margin: 0; font-weight: 600; }
.rv dd.wrap { white-space: pre-wrap; font-weight: 500; line-height: 1.5; }
.rv dd .muted { color: var(--nis-muted); font-weight: 500; }

/* consent */
.consent { display: flex; gap: 10px; align-items: flex-start; font-size: 13px; color: var(--nis-ink); line-height: 1.5; padding: 12px 14px; background: #f8fafc; border: 1.5px solid var(--nis-line-2); border-radius: 10px; cursor: pointer; transition: border-color .15s, background .15s; margin-bottom: 4px; }
.consent:hover { border-color: var(--nis-royal); background: #f1f5fd; }
.consent.bad { border-color: #dc2626; }
.consent input { position: absolute; opacity: 0; pointer-events: none; }
.consent .box { width: 20px; height: 20px; border-radius: 6px; border: 1.5px solid var(--nis-line-2); background: #fff; display: grid; place-items: center; flex-shrink: 0; margin-top: 1px; color: transparent; transition: background .15s, border-color .15s, color .15s; }
.consent input:checked ~ .box { background: linear-gradient(135deg, #0e7a44, #065f34); border-color: #065f34; color: #fff; }
.consent .txt a { color: var(--nis-royal); font-weight: 700; text-decoration: none; }
.consent .txt a:hover { text-decoration: underline; }
.consent-err { margin-bottom: 8px; }
.server-err { background: #fdecec; color: #c62828; font-size: 12.5px; padding: 10px 14px; border-radius: 8px; margin: 8px 0 0; font-weight: 600; }

/* nav */
.nav { display: flex; justify-content: space-between; gap: 12px; margin-top: 22px; }
.btn-primary { height: 44px; padding: 0 20px; border: 0; border-radius: 10px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; font: inherit; font-size: 14px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; box-shadow: 0 8px 20px rgba(27,47,134,.25); text-decoration: none; transition: box-shadow .15s, transform .08s; }
.btn-primary:hover:not(:disabled) { box-shadow: 0 10px 24px rgba(27,47,134,.32); }
.btn-primary:active { transform: translateY(1px); }
.btn-primary:disabled { opacity: .55; cursor: not-allowed; box-shadow: none; }
.btn-primary.sm { height: 42px; padding: 0 16px; font-size: 13px; }
.btn-ghost { height: 44px; padding: 0 20px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; background: #fff; color: var(--nis-ink-2); font: inherit; font-size: 13.5px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; text-decoration: none; transition: border-color .15s, color .15s; }
.btn-ghost:hover { border-color: var(--nis-muted); color: var(--nis-navy); }
.btn-ghost.sm { height: 42px; padding: 0 14px; font-size: 13px; }
.link-btn { background: transparent; border: 0; font: inherit; font-size: 12.5px; color: var(--nis-royal); font-weight: 700; cursor: pointer; padding: 0; }
.link-btn:hover { text-decoration: underline; }

/* transitions */
.slide-l-enter-active, .slide-l-leave-active, .slide-r-enter-active, .slide-r-leave-active { transition: opacity .22s ease, transform .22s ease; }
.slide-l-enter-from { opacity: 0; transform: translateX(28px); } .slide-l-leave-to { opacity: 0; transform: translateX(-28px); }
.slide-r-enter-from { opacity: 0; transform: translateX(-28px); } .slide-r-leave-to { opacity: 0; transform: translateX(28px); }
.grow-enter-active, .grow-leave-active { transition: opacity .2s, transform .2s; }
.grow-enter-from, .grow-leave-to { opacity: 0; transform: translateY(-4px); }
@media (prefers-reduced-motion: reduce) { .slide-l-enter-active, .slide-l-leave-active, .slide-r-enter-active, .slide-r-leave-active { transition: none; } }

/* success */
.success-wrap { flex: 1; display: grid; place-items: center; padding: 40px 24px; }
.success-card { max-width: 500px; width: 100%; background: #fff; border-radius: 20px; padding: 44px 44px 36px; text-align: center; box-shadow: 0 30px 60px rgba(15,23,42,.08); }
.success-ic { width: 72px; height: 72px; border-radius: 22px; background: linear-gradient(135deg, #0e7a44, #065f34); color: #fff; display: inline-grid; place-items: center; font-size: 30px; margin-bottom: 18px; box-shadow: 0 14px 30px rgba(14,122,68,.3); }
.success-card h1 { font-size: 28px; font-weight: 800; color: var(--nis-navy); margin: 0 0 8px; letter-spacing: -0.5px; }
.success-card .lead { font-size: 14px; color: var(--nis-muted); margin: 0 0 20px; line-height: 1.6; }
.ref { display: inline-flex; flex-direction: column; gap: 4px; padding: 14px 28px; border-radius: 12px; background: #f1f5f9; border: 1px dashed var(--nis-line-2); margin: 0 0 24px; }
.ref span { font-size: 10.5px; font-weight: 800; letter-spacing: 1.3px; text-transform: uppercase; color: var(--nis-muted); }
.ref strong { font-size: 24px; font-family: ui-monospace, 'SF Mono', Consolas, monospace; color: var(--nis-navy); letter-spacing: 1.5px; }
.success-actions { display: flex; gap: 10px; justify-content: center; margin-bottom: 14px; }

/* responsive */
@media (max-width: 1024px) {
  .apply-shell { grid-template-columns: 1fr; }
  .brand { padding: 32px 36px; min-height: 240px; }
  .brand-mid h2 { font-size: 28px; }
  .brand-bottom { display: flex; flex-direction: row; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }
  .brand-bottom small { display: none; }
  .form-side { padding: 32px 36px; }
}
@media (max-width: 640px) {
  .brand { padding: 24px 24px 28px; min-height: 180px; }
  .brand-mid h2 { font-size: 22px; }
  .brand-mid p { font-size: 13px; }
  .brand-bottom small { display: none; }
  .form-side { padding: 24px 20px; }
  .pane h1 { font-size: 22px; }
  .row-2, .row-2.ratio, .review { grid-template-columns: 1fr; }
  .phone-row { flex-direction: column; }
  .btn-send { width: 100%; justify-content: center; }
  .step .lbl { display: none; }
  .step:not(:last-child)::after { width: 24px; }
  .success-card { padding: 30px 24px 24px; }
}

.alerts-optin { display: flex; gap: 10px; align-items: flex-start; font-size: 12.5px; color: var(--nis-ink-2); line-height: 1.5; padding: 10px 12px; background: #f1fdf7; border: 1.5px solid #bbf7d0; border-radius: 10px; cursor: pointer; margin-top: 10px; transition: border-color .15s, background .15s; }
.alerts-optin:hover { border-color: #0e7a44; background: #ecfdf3; }
.alerts-optin input { position: absolute; opacity: 0; pointer-events: none; }
.alerts-optin .box { width: 18px; height: 18px; border-radius: 5px; border: 1.5px solid #86efac; background: #fff; display: grid; place-items: center; color: transparent; flex-shrink: 0; margin-top: 1px; transition: background .15s, border-color .15s, color .15s; font-size: 10px; }
.alerts-optin input:checked ~ .box { background: linear-gradient(135deg, #0e7a44, #065f34); border-color: #065f34; color: #fff; }

.add-guardian { width: 100%; height: 44px; border: 1.5px dashed var(--nis-line-2); border-radius: 10px; background: #f8fafc; color: var(--nis-ink-2); font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 8px; margin-top: 8px; transition: border-color .15s, color .15s, background .15s; }
.add-guardian:hover { border-color: var(--nis-royal); color: var(--nis-royal); background: #eef2fd; }
.g2-block { background: #f8fafc; border: 1px solid var(--nis-line); border-radius: 12px; padding: 16px 18px; margin-top: 10px; }
.g2-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
.g2-head h3 { font-size: 13px; font-weight: 800; color: var(--nis-navy); margin: 0; letter-spacing: -.1px; }
.g2-remove { background: transparent; border: 0; font: inherit; font-size: 12px; font-weight: 700; color: #c62828; cursor: pointer; display: inline-flex; align-items: center; gap: 4px; }
.g2-remove:hover { text-decoration: underline; }

/* ── Embed mode: drop the full-page chrome, render as a plain card ── */
.apply-page.embed { min-height: 0; background: transparent; display: block; padding: 0; }
.apply-page.embed .apply-shell { display: block; min-height: 0; grid-template-columns: 1fr; margin: 0; background: #fff; border-radius: 0; box-shadow: none; overflow: visible; }
.apply-page.embed .form-side { padding: 20px 28px 28px; justify-content: flex-start; }
.apply-page.embed .pane { max-width: none; }
.apply-page.embed .success-wrap { min-height: 0; padding: 48px 20px; background: transparent; }
.apply-page.embed .success-card { box-shadow: 0 10px 40px rgba(15,23,64,0.08); }
.apply-page.embed .step-rail { display: none; }
.apply-page.embed .pane h1 { font-size: 22px; margin: 0 0 22px; letter-spacing: -0.3px; }
/* Embed v9: boxed outlined fields, section headers, matches professional SMS admission forms */
.apply-page.embed .pane h1 { display: none; }
.apply-page.embed .field { margin-bottom: 16px !important; box-shadow: none !important; padding: 0 !important; border-radius: 0 !important; background: transparent !important; }
.apply-page.embed .field label {
  font-size: 12.5px;
  font-weight: 700;
  color: #1a2233;
  letter-spacing: 0;
  text-transform: none;
  margin-bottom: 6px;
  display: block;
}
.apply-page.embed .field label em {
  color: #dc2626;
  font-style: normal;
  margin-left: 2px;
}
.apply-page.embed .field input,
.apply-page.embed .field select,
.apply-page.embed .field textarea,
.apply-page.embed .field .phone-input {
  height: 38px;
  font-size: 13.5px;
  background: #fff;
  border: 1px solid #c3cad8;
  border-radius: 4px;
  padding: 0 10px;
  box-shadow: none;
  transition: border-color .15s, box-shadow .15s;
}
.apply-page.embed .field textarea { height: auto; min-height: 68px; padding: 8px 10px; line-height: 1.5; }
.apply-page.embed .field input:focus,
.apply-page.embed .field select:focus,
.apply-page.embed .field textarea:focus {
  outline: none;
  border-color: #2340b0;
  box-shadow: 0 0 0 2px rgba(35,64,176,.1);
}
.apply-page.embed .field.bad input,
.apply-page.embed .field.bad select,
.apply-page.embed .field.bad textarea { border-color: #dc2626; box-shadow: 0 0 0 2px rgba(220,38,38,.1); }
/* Sex segmented: radio-style with NISDAS royal */
.apply-page.embed .seg {
  height: 38px;
  border: 1px solid #c3cad8;
  border-radius: 4px;
  background: #fff;
  overflow: hidden;
  display: flex;
}
.apply-page.embed .seg button {
  font-size: 13px;
  background: transparent;
  color: #5b6478;
  font-weight: 600;
  flex: 1;
  height: 100%;
  border-radius: 0;
}
.apply-page.embed .seg button + button { border-left: 1px solid #e4e7ec; }
.apply-page.embed .seg button.on { background: #2340b0; color: #fff; }
/* Rows for 2 and 3 columns */
.apply-page.embed .row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.apply-page.embed .row-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 14px; }
/* Address group label spans the whole group */
.apply-page.embed .addr-group > label { display: block; font-size: 12.5px; font-weight: 700; color: #1a2233; margin-bottom: 8px; }
.apply-page.embed .addr-group .field { margin-bottom: 10px !important; }
.apply-page.embed .addr-group .field label { display: none; }
.apply-page.embed .addr-group .field input,
.apply-page.embed .addr-group .field select { height: 36px; }
/* Guardian sub-card matches reference image's grey card */
.apply-page.embed .guardian-card {
  background: #f5f7fa;
  border-radius: 6px;
  padding: 16px 18px;
  margin-bottom: 14px;
  position: relative;
}
.apply-page.embed .guardian-card .gh-head {
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 14px;
}
.apply-page.embed .guardian-card .gh-head h3 {
  font-size: 13.5px; font-weight: 800; color: #1f7a4d; margin: 0; letter-spacing: -.1px;
}
.apply-page.embed .guardian-card .gh-remove {
  background: transparent; border: 0; width: 24px; height: 24px; border-radius: 50%;
  display: grid; place-items: center; cursor: pointer; color: #5b6478;
  border: 1px solid #c3cad8;
}
.apply-page.embed .guardian-card .gh-remove:hover { color: #dc2626; border-color: #dc2626; }
/* Add-guardian button matches reference outlined style, NISDAS green */
.apply-page.embed .add-guardian {
  background: transparent; border: 1px solid #1f7a4d; color: #1f7a4d;
  font-weight: 700; font-size: 12.5px; padding: 6px 12px; border-radius: 4px;
  cursor: pointer; display: inline-flex; align-items: center; gap: 6px;
  width: auto !important; margin: 8px 0 20px; align-self: flex-start;
}
.apply-page.embed .add-guardian:hover { background: #1f7a4d; color: #fff; }
.apply-page.embed .sel i { right: 10px; }
.apply-page.embed .sel select { padding-right: 28px; appearance: none; }
.apply-page.embed .count { font-size: 10.5px; color: #8a93a6; }

@media (max-width: 760px) {
  .apply-page.embed .form-side { padding: 28px 22px 26px; }
}


/* Compact buttons matching reference image proportions */
.apply-page.embed .nav { display: flex; justify-content: flex-start; gap: 10px; margin-top: 18px; padding: 0; }
.apply-page.embed .nav .btn-primary {
  height: 40px; padding: 0 20px; font-size: 13.5px; font-weight: 700;
  border-radius: 4px; background: #1f7a4d !important; box-shadow: none !important;
  gap: 6px;
}
.apply-page.embed .nav .btn-primary:hover:not(:disabled) { background: #176139 !important; }
.apply-page.embed .nav .btn-ghost {
  height: 40px; padding: 0 16px; font-size: 13.5px;
  border-radius: 4px;
}

.apply-page.embed .embed-section-head {
  font-size: 14px; font-weight: 800; color: #1f7a4d;
  letter-spacing: .3px; margin: 10px 0 18px;
  padding-bottom: 8px; border-bottom: 2px solid #e4e7ec;
}
.apply-page.embed .pane + .pane { margin-top: 10px; }

/* Embed-mode step dots — small, calm, matches NISDAS palette */
.apply-page.embed .embed-step-dots { display:flex; align-items:center; gap:6px; margin: 2px 0 16px; }
.apply-page.embed .embed-step-dots .esd-dot { width:8px; height:8px; border-radius:50%; background:#e4e7ec; }
.apply-page.embed .embed-step-dots .esd-dot.on { background:#1f7a4d; box-shadow: 0 0 0 3px rgba(31,122,77,.15); }
.apply-page.embed .embed-step-dots .esd-dot.done { background:#1f7a4d; }
.apply-page.embed .embed-step-dots .esd-label { margin-left:8px; font-size:11.5px; font-weight:700; color:#5b6478; letter-spacing:.3px; text-transform:uppercase; }

</style>
