<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const props = defineProps<{ open: boolean; next?: string }>()
const emit = defineEmits<{ (e: 'close'): void }>()
const auth = useAuthStore()
const router = useRouter()
function landing(next?: string) {
  const role = auth.user?.role || ''
  if (['parent', 'student'].includes(role)) return '/portal'
  if (next && next.startsWith('/')) return next
  // Staff with Analytics open on the Intelligent dashboard; everyone else on the Dashboard
  return auth.can('analytics') ? '/analytics?tab=overview' : '/dashboard'
}

const ident = ref('')
const password = ref('')
const remember = ref(true)
const showPw = ref(false)
const forgot = ref(false)
const shake = ref(false)
const first = ref<HTMLInputElement | null>(null)

/* Two ways in: SMS code (parents, default) or password (staff) */
const mode = ref<'sms' | 'password'>((localStorage.getItem('nisdas.signin-mode') as 'sms' | 'password') || 'sms')
watch(mode, (m) => { auth.error = ''; localStorage.setItem('nisdas.signin-mode', m); setTimeout(() => (m === 'sms' ? phoneEl : first).value?.focus(), 60) })
const phoneEl = ref<HTMLInputElement | null>(null)
const phone = ref('')
const code = ref('')
const sms = ref<{ sent: boolean; sending: boolean; simulated: boolean; devCode: string; cooldown: number }>({ sent: false, sending: false, simulated: false, devCode: '', cooldown: 0 })
let cd: number | undefined
const phoneDigits = computed(() => phone.value.replace(/\D/g, ''))
const phoneOk = computed(() => { const d = phoneDigits.value; return (d.length === 10 && d.startsWith('0')) || (d.length === 12 && d.startsWith('233')) || (d.length === 9 && !d.startsWith('0')) })
const phoneE164 = computed(() => { const d = phoneDigits.value; return d.startsWith('233') ? `+${d}` : d.startsWith('0') ? `+233${d.slice(1)}` : `+233${d}` })
const phonePretty = computed(() => { const d = phoneE164.value.replace('+233', ''); return d.length === 9 ? `0${d.slice(0, 2)} ${d.slice(2, 5)} ${d.slice(5)}` : phone.value })
watch(phone, () => { if (sms.value.sent) { sms.value.sent = false; code.value = '' } })

async function sendSms() {
  if (!phoneOk.value) { auth.error = 'Enter a valid Ghana mobile number, e.g. 024 123 4567.'; return }
  sms.value.sending = true
  const r = await auth.otpSend(phoneE164.value)
  sms.value.sending = false
  if (!r) { shake.value = false; requestAnimationFrame(() => (shake.value = true)); return }
  sms.value = { sent: true, sending: false, simulated: !!r.simulated, devCode: r.dev_code || '', cooldown: 30 }
  code.value = ''
  window.clearInterval(cd); cd = window.setInterval(() => { if (--sms.value.cooldown <= 0) window.clearInterval(cd) }, 1000)
  setTimeout(() => document.querySelector<HTMLInputElement>('#sd-code')?.focus(), 60)
}
async function verifySms() {
  if (code.value.replace(/\D/g, '').length < 6) { auth.error = 'Enter the 6-digit code from the SMS.'; return }
  const ok = await auth.otpVerify(phoneE164.value, code.value, remember.value)
  if (ok) { emit('close'); router.push(landing(props.next)); return }
  shake.value = false; requestAnimationFrame(() => (shake.value = true))
}
watch(code, (v) => { if (v.replace(/\D/g, '').length === 6 && !auth.loading) verifySms() })

/* Recognise what the visitor is typing, to show the matching icon */
const kind = computed<'email' | 'phone' | 'admission' | 'none'>(() => {
  const v = ident.value.trim()
  if (!v) return 'none'
  if (v.includes('@')) return 'email'
  if (/^[+\d][\d\s()-]{5,}$/.test(v)) return 'phone'
  if (/[A-Za-z]/.test(v) && /\d/.test(v)) return 'admission'
  return 'none'
})
async function submit() {
  forgot.value = false
  const ok = await auth.login(ident.value, password.value, remember.value)
  if (ok) { emit('close'); router.push(landing(props.next)); return }
  shake.value = false; requestAnimationFrame(() => (shake.value = true))
}
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && props.open) emit('close') }
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => { window.removeEventListener('keydown', onKey); window.clearInterval(cd); document.body.style.overflow = '' })
watch(() => props.open, (v) => {
  document.body.style.overflow = v ? 'hidden' : ''
  if (v) { auth.error = ''; forgot.value = false; setTimeout(() => (mode.value === 'sms' ? phoneEl : first).value?.focus(), 380) }
})
</script>

<template>
  <Transition name="fade">
    <div v-if="open" class="sd-backdrop" @click="emit('close')"></div>
  </Transition>

  <aside class="sd" :class="{ 'is-open': open }" role="dialog" aria-modal="true" aria-labelledby="sd-title" :aria-hidden="!open">
    <!-- ───── Header: clean ───── -->
    <div class="sd-hero">
      <button type="button" class="sd-close" aria-label="Close sign in" @click="emit('close')">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
      </button>
      <div class="sd-hero-body">
        <img src="/img/app-logo.png" alt="" class="sd-badge" />
        <h2 id="sd-title" class="sd-title">Sign in to NISDAS</h2>
      </div>
    </div>

    <!-- ───── Mode switch ───── -->
    <div class="sd-modes" role="tablist">
      <button type="button" role="tab" :aria-selected="mode === 'sms'" :class="{ on: mode === 'sms' }" @click="mode = 'sms'">
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="2" width="14" height="20" rx="2"/><path d="M12 18h.01"/></svg>
        SMS code
      </button>
      <button type="button" role="tab" :aria-selected="mode === 'password'" :class="{ on: mode === 'password' }" @click="mode = 'password'">
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>
        Password
      </button>
    </div>

    <!-- ───── SMS sign-in ───── -->
    <form v-if="mode === 'sms'" class="sd-form" :class="{ shake }" @submit.prevent="sms.sent ? verifySms() : sendSms()" novalidate>
      <div class="fld" :class="{ filled: phone, phone: true }">
        <span class="fld-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.6a2 2 0 0 1-.5 2.1L8 9.7a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.8.3 1.7.5 2.6.7a2 2 0 0 1 1.7 2z"/></svg></span>
        <input ref="phoneEl" v-model="phone" id="sd-phone" type="tel" inputmode="tel" autocomplete="tel" required placeholder=" " :readonly="sms.sent" />
        <label for="sd-phone">Mobile number</label>
        <button v-if="sms.sent" type="button" class="fld-eye fld-change" @click="sms.sent = false; code = ''">Change</button>
      </div>
      <p class="fld-help">{{ sms.sent ? (sms.simulated ? 'SMS is in test mode — use the code shown below.' : `We sent a 6-digit code to ${phonePretty}.`) : 'The number registered with the school.' }}</p>

      <Transition name="grow">
        <div v-if="sms.sent" class="sd-code">
          <div class="fld code" :class="{ filled: code }">
            <span class="fld-ico" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 12h.01M12 12h.01M17 12h.01"/></svg></span>
            <input v-model="code" id="sd-code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required placeholder=" " />
            <label for="sd-code">6-digit code</label>
          </div>
          <div class="sd-code-row">
            <span v-if="sms.devCode" class="sd-dev">Test code: <b>{{ sms.devCode }}</b></span>
            <button type="button" class="link" :disabled="sms.cooldown > 0 || sms.sending" @click="sendSms">{{ sms.cooldown > 0 ? `Resend in ${sms.cooldown}s` : 'Resend code' }}</button>
          </div>
        </div>
      </Transition>

      <div class="sd-row">
        <label class="switch">
          <input type="checkbox" v-model="remember" />
          <span class="track"><span class="knob"></span></span>
          <span class="switch-txt">Keep me signed in</span>
        </label>
      </div>

      <Transition name="grow">
        <div v-if="auth.error" class="sd-error" role="alert">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 8v4M12 16h.01"/></svg>
          <span>{{ auth.error }}</span>
        </div>
      </Transition>

      <button class="sd-submit" type="submit" :disabled="auth.loading || sms.sending || (!sms.sent && !phoneOk) || (sms.sent && code.length < 6)">
        <span v-if="auth.loading || sms.sending" class="spin" aria-label="Please wait"></span>
        <template v-else>
          <span>{{ sms.sent ? 'Verify & sign in' : 'Send me a code' }}</span>
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>
        </template>
      </button>
    </form>

    <!-- ───── Password sign-in ───── -->
    <form v-else class="sd-form" :class="{ shake }" @submit.prevent="submit" novalidate>
      <!-- Identifier -->
      <div class="fld" :class="{ filled: ident, [kind]: true }">
        <span class="fld-ico" aria-hidden="true">
          <svg v-if="kind === 'email'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/></svg>
          <svg v-else-if="kind === 'phone'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.6a2 2 0 0 1-.5 2.1L8 9.7a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.8.3 1.7.5 2.6.7a2 2 0 0 1 1.7 2z"/></svg>
          <svg v-else-if="kind === 'admission'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2.2"/><path d="M5.5 17a3.5 3.5 0 0 1 7 0M14 9h4M14 13h4"/></svg>
          <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg>
        </span>
        <input ref="first" v-model="ident" id="sd-ident" type="text" autocomplete="username" required placeholder=" " />
        <label for="sd-ident">Email, phone or admission no.</label>
      </div>

      <!-- Password -->
      <div class="fld" :class="{ filled: password }">
        <span class="fld-ico" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>
        </span>
        <input v-model="password" id="sd-pw" :type="showPw ? 'text' : 'password'" autocomplete="current-password" required placeholder=" " />
        <label for="sd-pw">Password</label>
        <button type="button" class="fld-eye" :aria-label="showPw ? 'Hide password' : 'Show password'" @click="showPw = !showPw">
          <svg v-if="!showPw" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>
          <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3l18 18M10.6 10.6A3 3 0 0 0 13.4 13.4M9.9 5.1A10.4 10.4 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.1M6.2 6.2A17 17 0 0 0 2 12s3.5 7 10 7a10 10 0 0 0 4.6-1.1"/></svg>
        </button>
      </div>

      <!-- Remember / forgot -->
      <div class="sd-row">
        <label class="switch">
          <input type="checkbox" v-model="remember" />
          <span class="track"><span class="knob"></span></span>
          <span class="switch-txt">Keep me signed in</span>
        </label>
        <RouterLink to="/forgot-password" class="link" @click="emit('close')">Forgot password?</RouterLink>
      </div>

      <!-- Error -->
      <Transition name="grow">
        <div v-if="auth.error" class="sd-error" role="alert">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 8v4M12 16h.01"/></svg>
          <span>{{ auth.error }}</span>
        </div>
      </Transition>

      <!-- Submit -->
      <button class="sd-submit" type="submit" :disabled="auth.loading || !ident || !password">
        <span v-if="!auth.loading">Sign in</span>
        <span v-else class="spin" aria-label="Signing in"></span>
        <svg v-if="!auth.loading" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>
      </button>
    </form>

    <!-- ───── Apply ───── -->
    <div class="sd-or"></div>
    <RouterLink to="/apply" class="sd-apply" @click="emit('close')">
      <span class="sd-apply-ico">
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M12 18v-6M9 15h6"/></svg>
      </span>
      <span class="sd-apply-txt">
        <strong>Apply for admission</strong>
      </span>
      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="sd-apply-chev"><path d="m9 6 6 6-6 6"/></svg>
    </RouterLink>

    <p class="sd-trust">
      <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>
      Protected under the Data Protection Act, 2012 · <RouterLink to="/privacy" @click="emit('close')">Privacy notice</RouterLink>
    </p>
  </aside>
</template>

<style scoped>
/* ───────────── tokens ───────────── */
.sd { --navy:var(--nis-navy); --brand:var(--nis-brand); --royal:var(--nis-royal); --green:var(--nis-green); --mint:var(--nis-mint); --ink:var(--nis-ink); --ink2:var(--nis-ink-2); --muted:var(--nis-muted); --line:var(--nis-line); }

/* backdrop */
.sd-backdrop { position:fixed; inset:0; z-index:60; background:rgba(10,16,40,.55); backdrop-filter:blur(3px); }
.fade-enter-active,.fade-leave-active{transition:opacity .28s} .fade-enter-from,.fade-leave-to{opacity:0}

/* drawer shell — frosted glass over the school photograph.
   The photo is carried on ::before so the blur has something of its
   own to work on: whatever the visitor had scrolled to behind the
   panel would otherwise show through and change the contrast. */
.sd {
  position:fixed; top:0; right:0; height:100%; width:min(440px, 94vw); z-index:61;
  display:flex; flex-direction:column; overflow-y:auto; isolation:isolate;
  border-radius:22px 0 0 22px;
  box-shadow:-24px 0 70px rgba(6,11,30,.45), inset 1px 0 0 rgba(255,255,255,.28);
  transform:translateX(104%); transition:transform .42s cubic-bezier(.22,.9,.26,1);
  font-family:Inter, system-ui, sans-serif; color:#fff;
}
.sd::before {
  content:''; position:absolute; inset:0; z-index:-1; border-radius:inherit;
  background:url('/img/school.jpg') center/cover no-repeat;
  /* Blurred hard: the photograph is texture behind the glass, not a
     picture to look at. No scaling — a transformed pseudo-element
     overflows the panel and puts scrollbars on it. The overlay below
     covers the softened edges. */
  filter:blur(26px) saturate(115%);
}
.sd::after {
  content:''; position:absolute; inset:0; z-index:-1; border-radius:inherit;
  background:linear-gradient(180deg, rgba(12,22,58,.72), rgba(8,14,40,.84));
}
.sd.is-open { transform:none; }
/* staggered content reveal */
.sd > * { opacity:0; transform:translateY(10px); transition:opacity .35s ease, transform .35s ease; }
.sd.is-open > * { opacity:1; transform:none; }
.sd.is-open > *:nth-child(1){transition-delay:.08s} .sd.is-open > *:nth-child(2){transition-delay:.16s}
.sd.is-open > *:nth-child(3){transition-delay:.24s} .sd.is-open > *:nth-child(4){transition-delay:.3s} .sd.is-open > *:nth-child(5){transition-delay:.36s}

/* hero */
.sd-hero { position:relative; color:#fff; border-radius:22px 0 0 0; flex-shrink:0; border-bottom:1px solid rgba(255,255,255,.18); }
.sd-close { position:absolute; top:16px; right:16px; z-index:2; width:36px; height:36px; border-radius:50%; display:grid; place-items:center; color:#fff; background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.3); backdrop-filter:blur(6px); transition:background .15s, transform .15s; }
.sd-close:hover { background:rgba(255,255,255,.26); transform:rotate(90deg); }
.sd-hero-body { position:relative; z-index:1; padding:34px 30px 28px; text-align:center; }
.sd-badge { width:60px; height:60px; border-radius:50%; box-shadow:0 0 0 4px rgba(255,255,255,.18); display:block; margin:0 auto 16px; }
.sd-title { font-family:'Times New Roman', Times, serif; font-size:30px; font-weight:800; letter-spacing:-.4px; margin:6px 0 6px; line-height:1.1; color:#fff; }

/* mode switch */
.sd-modes { display:flex; gap:6px; margin:30px 30px 0; padding:6px; border-radius:14px; background:rgba(255,255,255,.10); border:1px solid rgba(255,255,255,.22); backdrop-filter:blur(10px); }
.sd-modes button { flex:1; display:inline-flex; align-items:center; justify-content:center; gap:8px; height:46px; border-radius:10px; border:0; background:transparent; font:inherit; font-size:13.5px; font-weight:700; color:rgba(255,255,255,.72); cursor:pointer; transition:background .15s, color .15s, box-shadow .15s; }
.sd-modes button.on { background:rgba(255,255,255,.92); color:var(--navy); }
.sd-code { display:flex; flex-direction:column; gap:8px; }
.fld.code input { font-family:ui-monospace, Menlo, Consolas, monospace; font-size:20px; letter-spacing:8px; font-weight:700; }
.sd-code-row { display:flex; justify-content:space-between; align-items:center; gap:10px; padding:0 4px; }
.sd-dev { font-size:12.5px; color:#ffe2b3; background:rgba(180,83,9,.32); border:1px solid rgba(255,200,130,.4); border-radius:999px; padding:2px 10px; }
.sd-dev b { font-family:ui-monospace, Menlo, Consolas, monospace; letter-spacing:1px; }
.fld-change { width:auto; padding:0 14px; font-size:12.5px; font-weight:700; color:var(--brand); }
.link:disabled { opacity:.5; cursor:default; text-decoration:none; }

/* form */
.sd-form { padding:46px 30px 6px; display:flex; flex-direction:column; gap:40px; }
.fld { position:relative; display:flex; align-items:center; height:64px; border:1px solid rgba(255,255,255,.30); border-radius:14px; background:rgba(255,255,255,.10); backdrop-filter:blur(10px); transition:border-color .16s, box-shadow .16s, background .16s; }
.fld:hover { border-color:#cfd6e1; }
.fld:focus-within { border-color:rgba(159,220,212,.85); box-shadow:0 0 0 4px rgba(127,212,200,.18); background:rgba(255,255,255,.14); }
.fld-ico { width:50px; display:grid; place-items:center; color:rgba(255,255,255,.75); transition:color .16s; }
.fld-ico svg { width:20px; height:20px; }
.fld:focus-within .fld-ico, .fld.filled .fld-ico { color:#9fdcd4; }
.fld.email .fld-ico, .fld.phone .fld-ico, .fld.admission .fld-ico { color:#9fdcd4; }
.fld input { flex:1; height:100%; border:0; outline:0; background:transparent; font:inherit; font-size:15.5px; color:#fff; padding:34px 14px 8px 0; }
.fld label { position:absolute; left:50px; top:50%; transform:translateY(-50%); font-size:15px; color:rgba(255,255,255,.78); pointer-events:none; transition:all .16s ease; }
.fld:focus-within label, .fld.filled label { top:11px; transform:none; font-size:11.5px; font-weight:700; letter-spacing:.3px; color:rgba(255,255,255,.92); text-transform:uppercase; }
.fld-eye { width:46px; height:100%; display:grid; place-items:center; color:rgba(255,255,255,.72); transition:color .15s; }
.fld-eye:hover { color:#fff; } .fld-eye svg { width:20px; height:20px; }
.fld-help { margin:-6px 0 0 4px; font-size:12.5px; color:rgba(255,255,255,.72); min-height:16px; transition:color .2s; }

.sd-row { display:flex; align-items:center; justify-content:space-between; gap:12px; margin-top:0; }
.switch { display:flex; align-items:center; gap:10px; cursor:pointer; font-size:13.5px; color:rgba(255,255,255,.88); user-select:none; }
.switch input { position:absolute; opacity:0; width:0; height:0; }
.track { width:40px; height:22px; border-radius:999px; background:rgba(255,255,255,.26); border:1px solid rgba(255,255,255,.3); position:relative; transition:background .18s; flex-shrink:0; }
.knob { position:absolute; top:3px; left:3px; width:16px; height:16px; border-radius:50%; background:#fff; box-shadow:0 1px 3px rgba(0,0,0,.25); transition:transform .18s; }
.switch input:checked + .track { background:#7fd4c8; border-color:#7fd4c8; }
.switch input:checked + .track .knob { transform:translateX(18px); }
.switch input:focus-visible + .track { box-shadow:0 0 0 4px rgba(18,31,92,.18); }
.link { font-size:13.5px; font-weight:600; color:rgba(255,255,255,.9); }
.link:hover { text-decoration:underline; }
.sd-note { font-size:13px; line-height:1.5; color:rgba(255,255,255,.88); background:rgba(255,255,255,.10); border-left:3px solid #7fd4c8; padding:10px 12px; border-radius:0 10px 10px 0; }

.sd-error { display:flex; align-items:flex-start; gap:10px; font-size:13.5px; color:#ffd9d4; background:rgba(190,60,48,.28); border:1px solid rgba(255,150,140,.45); backdrop-filter:blur(8px); border-radius:12px; padding:11px 13px; line-height:1.4; }
.sd-error svg { flex-shrink:0; margin-top:1px; }
.grow-enter-active,.grow-leave-active{transition:opacity .2s, transform .2s} .grow-enter-from,.grow-leave-to{opacity:0; transform:translateY(-4px)}

.sd-submit { margin-top:26px; height:58px; border-radius:12px; display:flex; align-items:center; justify-content:center; gap:10px;
  font-size:16px; font-weight:700; color:#0d2a3d; border:0;
  background:linear-gradient(100deg, #a8dbe8 0%, #8fd3cf 52%, #76c9bd 100%);
  box-shadow:0 10px 26px rgba(8,20,48,.30); transition:filter .15s, transform .15s; }
.sd-submit:hover:not(:disabled) { filter:brightness(1.06); transform:translateY(-1px); }
.sd-submit:active:not(:disabled) { transform:translateY(0); }
/* Disabled must read as "not yet", not as "broken". A flat muted fill
   does that; a see-through gradient looks like a rendering fault. */
.sd-submit:disabled { background:rgba(255,255,255,.18); color:rgba(255,255,255,.55); box-shadow:none; }
.spin { width:20px; height:20px; border-radius:50%; border:2.5px solid rgba(13,42,61,.3); border-top-color:#0d2a3d; animation:rot .7s linear infinite; }
@keyframes rot { to { transform:rotate(360deg) } }

/* shake on error */
.shake { animation:shake .45s cubic-bezier(.36,.07,.19,.97); }
@keyframes shake { 10%,90%{transform:translateX(-1px)} 20%,80%{transform:translateX(2px)} 30%,50%,70%{transform:translateX(-4px)} 40%,60%{transform:translateX(4px)} }

/* apply */
.sd-or { height:1px; margin:16px 30px 22px; background:rgba(255,255,255,.2); }
/* The secondary action is a link, not a second button. Giving it a
   coloured card made it compete with Sign in for the same attention. */
.sd-apply { margin:0 30px; display:flex; align-items:center; gap:10px; padding:4px 0; color:rgba(255,255,255,.92); text-decoration:none; transition:color .15s; }
.sd-apply:hover { color:#a8dbe8; }
.sd-apply-ico { display:none; }
.sd-apply-txt { display:flex; flex-direction:column; flex:1; min-width:0; }
.sd-apply-txt strong { font-size:14.5px; font-weight:600; color:inherit; }
.sd-apply-txt small { font-size:12.5px; color:rgba(255,255,255,.7); margin-top:2px; }
.sd-apply-chev { color:inherit; transition:transform .15s; } .sd-apply:hover .sd-apply-chev { transform:translateX(3px); }

.sd-trust { margin:auto 30px 22px; padding-top:22px; display:flex; align-items:center; flex-wrap:wrap; gap:4px 6px; font-size:11.5px; line-height:1.5; color:rgba(255,255,255,.66); }
.sd-trust a { color:rgba(255,255,255,.9); text-decoration:underline; }

@media (max-width: 480px) { .sd { width:100%; border-radius:0; box-shadow:none; } .sd-hero { border-radius:0; } .sd-form,.sd-or { padding-left:20px; padding-right:20px; } .sd-modes { margin-left:20px; margin-right:20px; } .sd-apply,.sd-trust { margin-left:20px; margin-right:20px; } }
@media (prefers-reduced-motion: reduce) { .sd, .sd > *, .shake { transition:none !important; animation:none !important; } }
</style>
