<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import QRCode from 'qrcode'

const props = defineProps<{ embed?: boolean }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'apply'): void }>()

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

// Where to send the user after a successful sign-in.
const nextPath = computed(() => {
  const q = route.query.next
  return typeof q === 'string' && q.startsWith('/') ? q : ''
})
function landing() {
  const role = auth.user?.role || ''
  if (['parent', 'student'].includes(role)) return '/portal'
  if (nextPath.value) return nextPath.value
  return auth.can('analytics') ? '/analytics?tab=overview' : '/dashboard'
}

// Mode remembered across visits — parents prefer SMS, staff prefer password.
const mode = ref<'sms' | 'password'>((localStorage.getItem('nisdas.signin-mode') as 'sms' | 'password') || 'sms')
watch(mode, (m) => { auth.error = ''; localStorage.setItem('nisdas.signin-mode', m) })

// ─── 2FA step ───
const twoFactor = ref(false)
const totpCode = ref('')

// ─── 2FA mandatory enrollment step (for Super Admin / Head / Admin / Bursar) ───
const twoFactorSetup = ref(false)
const setupSecret = ref('')
const setupUri = ref('')
const qrDataUrl = ref('')
const qrError = ref('')
const enrollCode = ref('')
const recoveryCodes = ref<string[] | null>(null)
const copyOk = ref(false)
const roleLabel = ref('')

// ─── Password sign-in ───
const ident = ref('')
const password = ref('')
const remember = ref(true)
const showPw = ref(false)
const shake = ref(false)

const kind = computed<'email' | 'phone' | 'admission' | 'none'>(() => {
  const v = ident.value.trim()
  if (!v) return 'none'
  if (v.includes('@')) return 'email'
  if (/^[+\d][\d\s()-]{5,}$/.test(v)) return 'phone'
  if (/[A-Za-z]/.test(v) && /\d/.test(v)) return 'admission'
  return 'none'
})

async function submit() {
  if (!ident.value || !password.value) return
  const ok = await auth.login(ident.value, password.value, remember.value)
  if (ok === 'two_factor') {
    twoFactor.value = true
    totpCode.value = ''
    setTimeout(() => document.querySelector<HTMLInputElement>('#sv-totp')?.focus(), 60)
    return
  }
  if (ok === 'two_factor_setup') {
    roleLabel.value = (auth as any)._preAuth?.role_label || 'this role'
    const info = await auth.requestTotpSetup()
    if (!info) {
      // backend said already enrolled → go to verify step
      twoFactor.value = true; totpCode.value = ''
      setTimeout(() => document.querySelector<HTMLInputElement>('#sv-totp')?.focus(), 60)
      return
    }
    setupSecret.value = info.secret
    setupUri.value = info.uri
    qrDataUrl.value = ''
    qrError.value = ''
    try {
      qrDataUrl.value = await QRCode.toDataURL(info.uri, {
        width: 220,
        margin: 1,
        errorCorrectionLevel: 'M',
        color: { dark: '#0f1f45', light: '#ffffff' },
      })
    } catch (e: any) {
      qrError.value = 'QR code could not be generated — use the setup key below.'
    }
    twoFactorSetup.value = true
    return
  }
  if (ok) { if (props.embed) emit('close'); router.push(landing()); return }
  shake.value = false; requestAnimationFrame(() => (shake.value = true))
}

async function confirmEnrollment() {
  if (enrollCode.value.replace(/\D/g, '').length < 6) return
  const res = await auth.confirmTotpSetup(enrollCode.value.trim())
  if (res.ok) {
    recoveryCodes.value = res.recovery_codes || []
    return
  }
  shake.value = false; requestAnimationFrame(() => (shake.value = true))
}

function finishEnrollment() {
  twoFactorSetup.value = false
  recoveryCodes.value = null
  if (props.embed) emit('close'); router.push(landing())
}

function cancelEnrollment() {
  twoFactorSetup.value = false
  recoveryCodes.value = null
  setupSecret.value = ''; setupUri.value = ''; qrDataUrl.value = ''; qrError.value = ''; enrollCode.value = ''
  auth.clearPreAuth()
  auth.error = ''
}

function copySecret() {
  navigator.clipboard?.writeText(setupSecret.value).then(() => {
    copyOk.value = true
    setTimeout(() => (copyOk.value = false), 1500)
  })
}
function copyRecovery() {
  if (recoveryCodes.value) navigator.clipboard?.writeText(recoveryCodes.value.join('\n'))
}

async function verifyTotp() {
  if (totpCode.value.replace(/\D/g, '').length < 6 && totpCode.value.length < 10) return
  const ok = await auth.verifyTotp(totpCode.value.trim())
  if (ok) { if (props.embed) emit('close'); router.push(landing()); return }
  shake.value = false; requestAnimationFrame(() => (shake.value = true))
}

function cancelTotp() {
  twoFactor.value = false
  totpCode.value = ''
  auth.clearPreAuth()
  auth.error = ''
}

// ─── SMS sign-in ───
const phone = ref('')
const code = ref('')
const sms = ref<{ sent: boolean; sending: boolean; simulated: boolean; devCode: string; cooldown: number }>({
  sent: false, sending: false, simulated: false, devCode: '', cooldown: 0,
})
let cd: number | undefined
const phoneDigits = computed(() => phone.value.replace(/\D/g, ''))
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
  return d.length === 9 ? `0${d.slice(0, 2)} ${d.slice(2, 5)} ${d.slice(5)}` : phone.value
})
watch(phone, () => { if (sms.value.sent) { sms.value.sent = false; code.value = '' } })

async function sendSms() {
  if (!phoneOk.value) { auth.error = 'Enter a valid Ghana mobile number, e.g. 024 123 4567.'; return }
  sms.value.sending = true
  const r = await auth.otpSend(phoneE164.value)
  sms.value.sending = false
  if (!r) { shake.value = false; requestAnimationFrame(() => (shake.value = true)); return }
  sms.value = { sent: true, sending: false, simulated: !!r.simulated, devCode: r.dev_code || '', cooldown: 30 }
  code.value = ''
  window.clearInterval(cd)
  cd = window.setInterval(() => { if (--sms.value.cooldown <= 0) window.clearInterval(cd) }, 1000)
  setTimeout(() => document.querySelector<HTMLInputElement>('#sv-code')?.focus(), 60)
}
async function verifySms() {
  if (code.value.replace(/\D/g, '').length < 6) { auth.error = 'Enter the 6-digit code from the SMS.'; return }
  const ok = await auth.otpVerify(phoneE164.value, code.value, remember.value)
  if (ok) { if (props.embed) emit('close'); router.push(landing()); return }
  shake.value = false; requestAnimationFrame(() => (shake.value = true))
}
watch(code, (v) => { if (v.replace(/\D/g, '').length === 6 && !auth.loading) verifySms() })

onMounted(() => {
  auth.error = ''
  setTimeout(() => {
    const el = mode.value === 'sms'
      ? document.querySelector<HTMLInputElement>('#sv-phone')
      : document.querySelector<HTMLInputElement>('#sv-ident')
    el?.focus()
  }, 80)
})
onBeforeUnmount(() => window.clearInterval(cd))

// If already signed in, bounce to the right landing straight away.
if (auth.isAuthenticated) {
  if (props.embed) emit('close'); router.replace(landing())
}
</script>

<template>
  <div class="signin-page" :class="{ embed: props.embed }">
    <!-- LEFT: brand with cover photo -->
    <aside v-if="!props.embed" class="brand">
      <div class="brand-top">
        <div class="logo-badge"><i class="fa-solid fa-graduation-cap"></i></div>
        <span class="brand-name">NISDAS</span>
      </div>
      <div class="brand-mid">
        <span class="session">School Management System</span>
        <h2>Welcome back.</h2>
        <p>Sign in to manage your classes, track your child, record collections, or run reports — whichever your role calls for.</p>
      </div>
      <div class="brand-bottom">
        <button v-if="props.embed" type="button" class="brand-link brand-link-btn" @click="emit('apply')"><i class="fa-regular fa-id-card"></i> New here? Apply for admission</button>
        <RouterLink v-else to="/apply" class="brand-link"><i class="fa-regular fa-id-card"></i> New here? Apply for admission</RouterLink>
        <small>Protected under Ghana's Data Protection Act, 2012</small>
      </div>
    </aside>

    <!-- RIGHT: form -->
    <section class="form-side">
      <RouterLink v-if="!props.embed" to="/" class="cancel-up" aria-label="Back to home"><i class="fa-solid fa-xmark"></i></RouterLink>

      <div class="form-card" :class="{ shake }">
        <h1>Sign in to NISDAS</h1>

        <!-- Mode switch -->
        <div v-if="!twoFactor && !twoFactorSetup" class="modes" role="tablist" aria-label="Sign-in method">
          <button type="button" role="tab" :aria-selected="mode === 'sms'" :class="{ on: mode === 'sms' }" @click="mode = 'sms'">
            <i class="fa-solid fa-mobile-screen-button"></i>
            SMS code
          </button>
          <button type="button" role="tab" :aria-selected="mode === 'password'" :class="{ on: mode === 'password' }" @click="mode = 'password'">
            <i class="fa-solid fa-lock"></i>
            Password
          </button>
        </div>

        <!-- ───── SMS form ───── -->
        <form v-if="!twoFactor && !twoFactorSetup && mode === 'sms'" @submit.prevent="sms.sent ? verifySms() : sendSms()" novalidate>
          <div class="field">
            <label for="sv-phone">Mobile number</label>
            <div class="phone-input">
              <span class="dial"><span class="flag"><span class="s1"></span><span class="s2"></span><span class="s3"></span></span>+233</span>
              <input id="sv-phone" v-model="phone" type="tel" inputmode="tel" autocomplete="tel" required placeholder="024 123 4567" :readonly="sms.sent" />
              <button v-if="sms.sent" type="button" class="change-btn" @click="sms.sent = false; code = ''">Change</button>
            </div>
          </div>

          <Transition name="grow">
            <div v-if="sms.sent" class="code-box">
              <p v-if="sms.simulated">SMS is in test mode — use the code shown below.</p>
              <p v-else>We sent a 6-digit code to <b>{{ phonePretty }}</b>.</p>
              <div class="code-row">
                <input id="sv-code" v-model="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" required placeholder="••••••" />
                <button type="button" class="link-btn" :disabled="sms.cooldown > 0 || sms.sending" @click="sendSms">
                  {{ sms.cooldown > 0 ? `Resend in ${sms.cooldown}s` : 'Resend code' }}
                </button>
              </div>
              <span v-if="sms.devCode" class="dev-chip">Test code · {{ sms.devCode }}</span>
            </div>
          </Transition>

          <label class="remember">
            <input type="checkbox" v-model="remember" />
            <span class="track"><span class="knob"></span></span>
            <span>Keep me signed in</span>
          </label>

          <Transition name="grow">
            <p v-if="auth.error" class="err" role="alert">
              <i class="fa-solid fa-circle-exclamation"></i> {{ auth.error }}
            </p>
          </Transition>

          <button class="submit" type="submit" :disabled="auth.loading || sms.sending || (!sms.sent && !phoneOk) || (sms.sent && code.length < 6)">
            <i v-if="auth.loading || sms.sending" class="fa-solid fa-circle-notch fa-spin"></i>
            <i v-else class="fa-solid fa-arrow-right"></i>
            {{ sms.sent ? 'Verify & sign in' : 'Send me a code' }}
          </button>
        </form>

        <!-- ───── 2FA mandatory enrollment step ───── -->
        <div v-if="twoFactorSetup" class="totp-form enroll-form">
          <template v-if="!recoveryCodes">
            <div class="totp-ic enroll-ic"><i class="fa-solid fa-key"></i></div>
            <h2 class="totp-title">Set up two-factor</h2>
            <p class="totp-sub">{{ roleLabel }} accounts must use 2FA. Add this key to an authenticator app (Google Authenticator, 1Password, Authy, Microsoft Authenticator), then enter the code it shows.</p>

            <div class="setup-box">
              <div v-if="qrDataUrl" class="qr-panel">
                <img :src="qrDataUrl" alt="2FA QR code" width="180" height="180" />
                <p class="qr-hint">Scan this QR code with your authenticator app.<br/>Can't scan? Enter the setup key below instead.</p>
              </div>
              <p v-else-if="qrError" class="qr-err">{{ qrError }}</p>
              <div v-else class="qr-loading">Generating QR code…</div>
              <small>Setup key</small>
              <div class="secret-row">
                <code>{{ setupSecret }}</code>
                <button type="button" class="mini" @click="copySecret">
                  <i class="fa-regular" :class="copyOk ? 'fa-circle-check' : 'fa-copy'"></i>
                  {{ copyOk ? 'Copied' : 'Copy' }}
                </button>
              </div>
              <a :href="setupUri" class="mobile-link"><i class="fa-solid fa-mobile-screen-button"></i> On mobile · tap to open your authenticator app</a>
            </div>

            <form @submit.prevent="confirmEnrollment" class="confirm-form">
              <div class="field">
                <label for="sv-enroll">6-digit code</label>
                <input id="sv-enroll" v-model="enrollCode" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="••••••" class="code-in" />
              </div>
              <Transition name="grow">
                <p v-if="auth.error" class="err" role="alert"><i class="fa-solid fa-circle-exclamation"></i> {{ auth.error }}</p>
              </Transition>
              <button class="submit" type="submit" :disabled="auth.loading || enrollCode.length < 6">
                <i v-if="auth.loading" class="fa-solid fa-circle-notch fa-spin"></i>
                <i v-else class="fa-solid fa-check"></i>
                {{ auth.loading ? 'Confirming…' : 'Confirm & sign in' }}
              </button>
            </form>
            <button type="button" class="link-back" @click="cancelEnrollment"><i class="fa-solid fa-arrow-left"></i> Cancel &amp; sign out</button>
          </template>

          <!-- Recovery codes after enrollment -->
          <template v-else>
            <div class="rc-ic"><i class="fa-solid fa-life-ring"></i></div>
            <h2 class="totp-title">Save your recovery codes</h2>
            <p class="totp-sub">Each code is one-time use. Keep them somewhere safe. If you lose your phone, one of these signs you in.</p>
            <ul class="rc-list">
              <li v-for="c in recoveryCodes" :key="c"><code>{{ c }}</code></li>
            </ul>
            <div class="rc-actions">
              <button type="button" class="btn-ghost" @click="copyRecovery"><i class="fa-regular fa-copy"></i> Copy all</button>
              <button type="button" class="submit" @click="finishEnrollment">
                <i class="fa-solid fa-arrow-right"></i> Continue
              </button>
            </div>
          </template>
        </div>

        <!-- ───── 2FA verification step ───── -->
        <form v-else-if="twoFactor" @submit.prevent="verifyTotp" novalidate class="totp-form">
          <div class="totp-ic"><i class="fa-solid fa-shield-halved"></i></div>
          <h2 class="totp-title">Two-factor code</h2>
          <p class="totp-sub">Open your authenticator app and enter the 6-digit code. A recovery code also works here.</p>
          <div class="field">
            <label for="sv-totp">Code</label>
            <input id="sv-totp" v-model="totpCode" inputmode="numeric" autocomplete="one-time-code" maxlength="11" placeholder="••••••" class="code-in" />
          </div>
          <Transition name="grow">
            <p v-if="auth.error" class="err" role="alert"><i class="fa-solid fa-circle-exclamation"></i> {{ auth.error }}</p>
          </Transition>
          <button class="submit" type="submit" :disabled="auth.loading || totpCode.length < 6">
            <i v-if="auth.loading" class="fa-solid fa-circle-notch fa-spin"></i>
            <i v-else class="fa-solid fa-check"></i>
            {{ auth.loading ? 'Verifying…' : 'Verify &amp; sign in' }}
          </button>
          <button type="button" class="link-back" @click="cancelTotp"><i class="fa-solid fa-arrow-left"></i> Use a different account</button>
        </form>

        <!-- ───── Password form ───── -->
        <form v-else-if="mode === 'password'" @submit.prevent="submit" novalidate>
          <div class="field">
            <label for="sv-ident">Email, phone or admission no.</label>
            <div class="input-wrap">
              <i v-if="kind === 'email'" class="fa-regular fa-envelope lead-ic"></i>
              <i v-else-if="kind === 'phone'" class="fa-solid fa-phone lead-ic"></i>
              <i v-else-if="kind === 'admission'" class="fa-solid fa-id-card-clip lead-ic"></i>
              <i v-else class="fa-regular fa-user lead-ic"></i>
              <input id="sv-ident" v-model="ident" type="text" autocomplete="username" required placeholder="you@school.edu.gh or 024…" />
            </div>
          </div>

          <div class="field">
            <label for="sv-pw">Password</label>
            <div class="input-wrap">
              <i class="fa-solid fa-lock lead-ic"></i>
              <input id="sv-pw" v-model="password" :type="showPw ? 'text' : 'password'" autocomplete="current-password" required placeholder="Enter your password" />
              <button type="button" class="eye" @click="showPw = !showPw" :aria-label="showPw ? 'Hide password' : 'Show password'">
                <i class="fa-solid" :class="showPw ? 'fa-eye-slash' : 'fa-eye'"></i>
              </button>
            </div>
          </div>

          <div class="line-row">
            <label class="remember">
              <input type="checkbox" v-model="remember" />
              <span class="track"><span class="knob"></span></span>
              <span>Keep me signed in</span>
            </label>
            <RouterLink to="/forgot-password" class="forgot">Forgot password?</RouterLink>
          </div>

          <Transition name="grow">
            <p v-if="auth.error" class="err" role="alert">
              <i class="fa-solid fa-circle-exclamation"></i> {{ auth.error }}
            </p>
          </Transition>

          <button class="submit" type="submit" :disabled="auth.loading || !ident || !password">
            <i v-if="auth.loading" class="fa-solid fa-circle-notch fa-spin"></i>
            <i v-else class="fa-solid fa-arrow-right"></i>
            {{ auth.loading ? 'Signing in…' : 'Sign in' }}
          </button>
        </form>

        <div class="apply-row">
          <span>New family at NISDAS?</span>
          <button v-if="props.embed" type="button" class="apply-link" @click="emit('apply')">Apply for admission <i class="fa-solid fa-arrow-right"></i></button>
          <RouterLink v-else to="/apply" class="apply-link">Apply for admission <i class="fa-solid fa-arrow-right"></i></RouterLink>
          <a href="https://wa.me/233000000000?text=Hi%2C%20I%20am%20having%20trouble%20signing%20in%20to%20NISDAS" target="_blank" rel="noopener" class="help-link"><i class="fa-brands fa-whatsapp"></i> Having trouble? Message the admissions office</a>
        </div>
      </div>

      <footer class="fine-print">
        Protected under the <RouterLink to="/privacy#rights">Privacy notice</RouterLink> &amp; <RouterLink to="/terms#account">Terms</RouterLink>
      </footer>
    </section>
  </div>
</template>

<style scoped>
.signin-page { min-height: 100vh; background: #eef2f8; display: grid; grid-template-columns: 1fr 1.25fr; }

/* ── Brand side ─────────────────────────────── */
.brand {
  background:
    linear-gradient(135deg, rgba(15,23,64,0.88) 0%, rgba(27,47,134,0.82) 55%, rgba(35,64,176,0.74) 100%),
    url('/img/school.jpg') center/cover no-repeat;
  color: #fff;
  padding: 48px 56px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  position: relative;
  overflow: hidden;
}
.brand::before { content: ''; position: absolute; inset: 0; box-shadow: inset 0 0 160px rgba(10,15,45,0.55); pointer-events: none; z-index: 0; }
.brand::after { content: ''; position: absolute; left: -110px; bottom: -110px; width: 400px; height: 400px; background: radial-gradient(circle, rgba(0,163,138,.30), transparent 70%); border-radius: 50%; pointer-events: none; z-index: 0; }
.brand > * { position: relative; z-index: 1; }

.brand-top { display: flex; align-items: center; gap: 12px; }
.logo-badge { width: 44px; height: 44px; border-radius: 13px; background: #fff; color: #1b2f86; display: grid; place-items: center; font-size: 19px; box-shadow: 0 10px 22px rgba(0,0,0,.25); }
.brand-name { font-size: 18px; font-weight: 800; letter-spacing: .5px; }

.brand-mid { max-width: 420px; }
.session { font-size: 11px; font-weight: 800; letter-spacing: 1.6px; text-transform: uppercase; color: #79f3cf; display: block; margin-bottom: 10px; }
.brand-mid h2 { font-size: 40px; font-weight: 800; margin: 0 0 14px; letter-spacing: -0.7px; line-height: 1.1; }
.brand-mid p { font-size: 15px; opacity: .85; line-height: 1.6; margin: 0; max-width: 380px; }

.brand-bottom { display: flex; flex-direction: column; gap: 10px; }
.brand-link { color: #fff; font-size: 13.5px; text-decoration: none; display: inline-flex; align-items: center; gap: 8px; font-weight: 700; width: fit-content; padding: 10px 14px; border: 1px solid rgba(255,255,255,.22); border-radius: 10px; transition: background .15s, border-color .15s; }
.brand-link:hover { background: rgba(255,255,255,.12); border-color: rgba(255,255,255,.4); }
.brand-bottom small { opacity: .6; font-size: 11.5px; letter-spacing: .4px; text-transform: uppercase; font-weight: 700; }

/* ── Form side ──────────────────────────────── */
.form-side { padding: 44px 56px 28px; display: flex; flex-direction: column; justify-content: center; align-items: center; position: relative; }
.cancel-up { position: absolute; top: 20px; right: 24px; width: 36px; height: 36px; border-radius: 10px; background: #fff; color: var(--nis-muted); display: grid; place-items: center; text-decoration: none; border: 1px solid var(--nis-line); transition: color .15s, border-color .15s; }
.cancel-up:hover { color: var(--nis-navy); border-color: var(--nis-ink-2); }

.form-card { width: 100%; max-width: 440px; background: #fff; border-radius: 16px; padding: 36px 40px 32px; box-shadow: 0 10px 40px rgba(15,23,64,.08); }
.form-card.shake { animation: shake .36s ease; }
@keyframes shake { 0%, 100% { transform: translateX(0); } 20%, 60% { transform: translateX(-6px); } 40%, 80% { transform: translateX(6px); } }
.form-card h1 { font-size: 22px; font-weight: 800; color: var(--nis-navy); margin: 0 0 24px; letter-spacing: -0.3px; text-align: center; }

.modes { display: grid; grid-template-columns: 1fr 1fr; background: transparent; border-bottom: 1px solid #e4e7ec; padding: 0; margin-bottom: 26px; }
.modes button { background: transparent; border: 0; font: inherit; font-size: 13px; font-weight: 700; color: #5b6478; padding: 12px 8px; border-radius: 0; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 8px; transition: color .15s, border-color .15s; border-bottom: 2px solid transparent; margin-bottom: -1px; }
.modes button.on { background: transparent; color: #1f7a4d; border-bottom-color: #1f7a4d; box-shadow: none; }

.field { margin-bottom: 14px; box-shadow: none !important; padding: 0 !important; border-radius: 0 !important; background: transparent !important; }
.field label { display: block; font-size: 12.5px; font-weight: 600; color: #5b6478; margin-bottom: 6px; text-transform: none; letter-spacing: 0; }
.input-wrap { position: relative; }
.lead-ic { position: absolute; left: 6px; top: 50%; transform: translateY(-50%); color: #8a93a6; font-size: 13px; pointer-events: none; }
.input-wrap input { width: 100%; height: 40px; padding: 0 40px 0 34px; border: 0; border-bottom: 1px solid #e4e7ec; border-radius: 0; background: transparent; font: inherit; font-size: 14.5px; color: var(--nis-ink); transition: border-color .15s; }
.input-wrap input:focus { outline: none; border-bottom: 2px solid #2340b0; padding-bottom: 0; }
.eye { position: absolute; right: 6px; top: 50%; transform: translateY(-50%); width: 32px; height: 32px; border-radius: 8px; border: 0; background: transparent; color: var(--nis-muted); cursor: pointer; display: grid; place-items: center; font-size: 13px; }
.eye:hover { color: var(--nis-navy); background: #f1f5f9; }

/* Phone number */
.phone-input { display: flex; border: 0; border-bottom: 1px solid #e4e7ec; border-radius: 0; background: transparent; transition: border-color .15s; }
.phone-input:focus-within { border-bottom: 2px solid #2340b0; }
.phone-input .dial { display: flex; align-items: center; gap: 8px; padding: 0 12px; background: #f1f5f9; color: var(--nis-ink-2); font-size: 13.5px; font-weight: 600; border-right: 1.5px solid var(--nis-line-2); white-space: nowrap; }
.phone-input .flag { display: inline-flex; flex-direction: column; width: 18px; height: 12px; border-radius: 2px; overflow: hidden; box-shadow: 0 0 0 1px rgba(0,0,0,.08); }
.phone-input .flag .s1 { background: #ce1126; height: 4px; }
.phone-input .flag .s2 { background: #fcd116; height: 4px; }
.phone-input .flag .s3 { background: #006b3f; height: 4px; }
.phone-input input { border: 0; border-radius: 0; height: 42px; flex: 1; min-width: 0; padding: 0 12px; font: inherit; font-size: 14px; background: transparent; }
.phone-input input:focus { outline: none; }
.phone-input input[readonly] { background: #e8f8f0; color: #065f34; font-weight: 600; }
.change-btn { background: transparent; border: 0; font: inherit; font-size: 12px; font-weight: 700; color: var(--nis-royal); padding: 0 14px; cursor: pointer; border-left: 1.5px solid var(--nis-line-2); }
.change-btn:hover { background: #f1f5f9; }

/* Code box */
.code-box { margin: 14px 0 18px; padding: 0; background: transparent; border: 0; border-radius: 0; }
.code-box p { font-size: 12.5px; color: var(--nis-muted); margin: 0 0 10px; }
.code-row { display: flex; gap: 8px; align-items: center; }
.code-row input { flex: 1; height: 44px; text-align: center; letter-spacing: 8px; font-size: 18px; font-weight: 800; font-family: ui-monospace, 'SF Mono', Consolas, monospace; border: 0; border-bottom: 1px solid #e4e7ec; border-radius: 0; background: transparent; }
.code-row input:focus { outline: none; border-bottom: 2px solid #2340b0; }
.link-btn { background: transparent; border: 0; font: inherit; font-size: 12.5px; color: var(--nis-royal); font-weight: 700; cursor: pointer; padding: 6px 10px; }
.link-btn:disabled { color: var(--nis-muted); cursor: not-allowed; }
.link-btn:not(:disabled):hover { text-decoration: underline; }
.dev-chip { display: inline-block; margin-top: 8px; font-size: 11px; font-weight: 700; color: #b26a00; background: #fef3c7; padding: 4px 10px; border-radius: 6px; }

/* Remember + forgot row */
.line-row { display: flex; justify-content: space-between; align-items: center; margin: 4px 0 16px; }
.remember { display: inline-flex; align-items: center; gap: 10px; cursor: pointer; font-size: 13px; color: var(--nis-ink-2); user-select: none; }
.remember input { position: absolute; opacity: 0; pointer-events: none; }
.remember .track { width: 34px; height: 20px; background: #cbd5e1; border-radius: 999px; position: relative; transition: background .18s; }
.remember .knob { position: absolute; top: 2px; left: 2px; width: 16px; height: 16px; background: #fff; border-radius: 50%; box-shadow: 0 1px 3px rgba(0,0,0,.2); transition: transform .18s; }
.remember input:checked ~ .track { background: var(--nis-royal); }
.remember input:checked ~ .track .knob { transform: translateX(14px); }
.forgot { font-size: 12.5px; font-weight: 600; color: #1f7a4d; text-decoration: none; }
.forgot:hover { text-decoration: underline; }

/* Error */
.err { background: #fdecec; color: #c62828; font-size: 12.5px; padding: 10px 14px; border-radius: 8px; margin: 0 0 12px; display: flex; gap: 8px; align-items: center; font-weight: 600; }

/* Submit */
.submit { width: 100%; height: 44px; border: 0; border-radius: 4px; background: #1f7a4d; color: #fff; font: inherit; font-size: 14px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 10px; box-shadow: none; margin-top: 10px; transition: background .15s, transform .08s; }
.submit:hover:not(:disabled) { background: #176139; }
.submit:active { transform: translateY(1px); }
.submit:disabled { opacity: .55; cursor: not-allowed; box-shadow: none; }

/* Apply hint */
.apply-row { margin-top: 20px; padding-top: 18px; border-top: 1px solid var(--nis-line); display: flex; flex-direction: column; align-items: center; gap: 4px; }
.apply-row span { font-size: 12.5px; color: var(--nis-muted); }
.apply-link { color: #1f7a4d; font-size: 13.5px; font-weight: 700; text-decoration: none; display: inline-flex; align-items: center; gap: 6px; }
.apply-link:hover { gap: 10px; }

/* Transitions */
.grow-enter-active, .grow-leave-active { transition: opacity .2s, transform .2s; }
.grow-enter-from, .grow-leave-to { opacity: 0; transform: translateY(-4px); }

.fine-print { margin-top: 18px; font-size: 11.5px; color: var(--nis-muted); text-align: center; }
.fine-print a { color: var(--nis-muted); text-decoration: none; }
.fine-print a:hover { color: var(--nis-navy); }

/* Responsive */
@media (max-width: 1024px) {
  .signin-page { grid-template-columns: 1fr; }
  .brand { padding: 32px 36px; min-height: 240px; }
  .brand-mid h2 { font-size: 30px; }
  .brand-bottom small { display: none; }
  .form-side { padding: 32px 24px 24px; }
}
@media (max-width: 640px) {
  .brand { padding: 24px 24px 28px; min-height: 170px; }
  .brand-mid h2 { font-size: 22px; }
  .brand-mid p { font-size: 13px; }
  .form-side { padding: 20px 16px; }
  .form-card { padding: 28px 24px 24px; }
  .form-card h1 { font-size: 20px; }
}

.totp-form { text-align: center; }
.totp-ic { width: 60px; height: 60px; border-radius: 18px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; display: inline-grid; place-items: center; font-size: 26px; margin-bottom: 14px; box-shadow: 0 10px 22px rgba(27,47,134,.25); }
.totp-title { font-size: 20px; font-weight: 800; color: var(--nis-navy); margin: 0 0 6px; letter-spacing: -0.3px; }
.totp-sub { font-size: 13px; color: var(--nis-muted); margin: 0 0 20px; line-height: 1.5; }
.code-in { text-align: center; letter-spacing: 8px; font-size: 20px; font-weight: 800; font-family: ui-monospace, 'SF Mono', Consolas, monospace; }
.link-back { background: transparent; border: 0; font: inherit; font-size: 12.5px; color: var(--nis-muted); font-weight: 700; cursor: pointer; margin-top: 14px; display: inline-flex; align-items: center; gap: 6px; }
.link-back:hover { color: var(--nis-navy); }

.enroll-form { text-align: left; }
.enroll-ic { background: linear-gradient(135deg, #0e7a44, #065f34); }
.enroll-form .totp-title, .enroll-form .totp-sub { text-align: center; }
.setup-box { background: #f8fafc; border: 1px solid var(--nis-line); border-radius: 12px; padding: 14px 16px; margin: 16px 0; }
.setup-box small { display: block; font-size: 10.5px; font-weight: 800; color: var(--nis-muted); text-transform: uppercase; letter-spacing: .5px; margin-bottom: 6px; }
.qr-panel { display: flex; flex-direction: column; align-items: center; gap: 10px; padding: 14px; background: #fff; border: 1px solid var(--nis-line); border-radius: 10px; margin-bottom: 14px; }
.qr-panel img { display: block; width: 180px; height: 180px; border-radius: 6px; }
.qr-hint { font-size: 12px; color: var(--nis-ink-2); line-height: 1.5; margin: 0; text-align: center; }
.qr-loading { padding: 70px 0; text-align: center; font-size: 12px; color: var(--nis-ink-2); margin-bottom: 14px; background: #f8fafc; border: 1px dashed var(--nis-line); border-radius: 10px; }
.qr-err { padding: 12px; text-align: center; font-size: 12px; color: #b45309; background: #fef3c7; border: 1px solid #fde68a; border-radius: 10px; margin: 0 0 14px; }
.secret-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; background: #fff; border: 1px solid var(--nis-line); border-radius: 8px; padding: 10px 12px; margin-bottom: 10px; }
.secret-row code { font-family: ui-monospace, 'SF Mono', Consolas, monospace; font-size: 13px; letter-spacing: 1px; color: var(--nis-navy); word-break: break-all; }
.mini { background: transparent; border: 0; font: inherit; font-size: 12px; font-weight: 700; color: var(--nis-royal); cursor: pointer; display: inline-flex; align-items: center; gap: 4px; flex-shrink: 0; }
.mini:hover { text-decoration: underline; }
.mobile-link { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 700; color: var(--nis-royal); text-decoration: none; }
.mobile-link:hover { text-decoration: underline; }
.confirm-form .field { margin-bottom: 10px; }
.rc-ic { width: 60px; height: 60px; border-radius: 18px; background: #f59e0b; color: #fff; display: inline-grid; place-items: center; font-size: 26px; margin-bottom: 14px; }
.rc-list { list-style: none; padding: 0; margin: 10px 0 18px; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.rc-list li { padding: 8px 10px; background: #fff8e6; border: 1px solid #fde8b0; border-radius: 8px; text-align: center; }
.rc-list code { font-family: ui-monospace, 'SF Mono', Consolas, monospace; font-size: 12.5px; font-weight: 700; color: var(--nis-navy); letter-spacing: 1px; }
.rc-actions { display: flex; gap: 10px; }
.rc-actions .btn-ghost { flex: 1; height: 44px; justify-content: center; }
.rc-actions .submit { flex: 1; margin-top: 0; }

/* Embed mode — rendered inside the Home-page drawer */
.signin-page.embed { min-height: 0; background: transparent; display: block; padding: 0; }
.signin-page.embed .form-side { padding: 16px 18px 20px; min-height: 0; justify-content: flex-start; }
.signin-page.embed .form-card { box-shadow: none; border-radius: 0; padding: 8px 4px 4px; max-width: none; }
.signin-page.embed .form-card > h1 { display: none; }

.signin-page.embed .fine-print { margin-top: 12px; }


.help-link { font-size: 12.5px; color: #5b6478; text-decoration: none; display: inline-flex; align-items: center; gap: 6px; margin-top: 10px; font-weight: 600; transition: color .15s; }
.help-link:hover { color: #1f7a4d; }
.help-link .fa-whatsapp { color: #25D366; font-size: 14px; }


.apply-link { background: transparent; border: 0; padding: 0; font: inherit; cursor: pointer; }

</style>
