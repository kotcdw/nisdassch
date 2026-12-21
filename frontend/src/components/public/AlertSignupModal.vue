<script setup lang="ts">
import { nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { api } from '@/lib/api'

const props = defineProps<{ open: boolean }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const phone = ref('')
const label = ref('')
const code = ref('')
const otp = reactive({ sent: false, sending: false, verifying: false, simulated: false, devCode: '', cooldown: 0, error: '' })
const done = ref(false)
let cd: number | undefined

const digits = () => phone.value.replace(/\D/g, '')
const phoneOk = () => {
  const d = digits()
  return (d.length === 10 && d.startsWith('0')) || (d.length === 12 && d.startsWith('233')) || (d.length === 9 && !d.startsWith('0'))
}
const phoneE164 = () => {
  const d = digits()
  return d.startsWith('233') ? `+${d}` : d.startsWith('0') ? `+233${d.slice(1)}` : `+233${d}`
}

async function sendCode() {
  if (!phoneOk()) { otp.error = 'Enter a valid Ghana mobile number.'; return }
  otp.sending = true; otp.error = ''
  try {
    const { data } = await api.post('/public/alerts/subscribe/', { phone: phoneE164(), label: label.value.trim() })
    otp.sent = true; otp.simulated = !!data.simulated; otp.devCode = data.dev_code || ''
    otp.cooldown = 30; code.value = ''
    window.clearInterval(cd)
    cd = window.setInterval(() => { if (--otp.cooldown <= 0) window.clearInterval(cd) }, 1000)
    nextTick(() => document.querySelector<HTMLInputElement>('#alert-code')?.focus())
  } catch (e: any) {
    otp.error = e?.response?.data?.detail || 'We could not send the code. Please try again.'
  } finally { otp.sending = false }
}

async function verify() {
  if (code.value.replace(/\D/g, '').length < 6) { otp.error = 'Enter the 6-digit code.'; return }
  otp.verifying = true; otp.error = ''
  try {
    await api.post('/public/alerts/verify/', { phone: phoneE164(), code: code.value })
    done.value = true
  } catch (e: any) {
    otp.error = e?.response?.data?.detail || 'That code did not work.'
  } finally { otp.verifying = false }
}

function close() {
  emit('close')
  // Reset after animation so a re-open starts fresh
  setTimeout(() => {
    phone.value = ''; label.value = ''; code.value = ''
    otp.sent = false; otp.sending = false; otp.verifying = false
    otp.simulated = false; otp.devCode = ''; otp.cooldown = 0; otp.error = ''
    done.value = false
  }, 250)
}

watch(() => props.open, (v) => {
  if (v) nextTick(() => document.querySelector<HTMLInputElement>('#alert-phone')?.focus())
})
onBeforeUnmount(() => window.clearInterval(cd))
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="open" class="alert-backdrop" @click="close"></div>
    </Transition>
    <Transition name="pop">
      <div v-if="open" class="alert-modal" role="dialog" aria-modal="true" aria-labelledby="alert-title">
        <button type="button" class="close-x" @click="close" aria-label="Close"><i class="fa-solid fa-xmark"></i></button>

        <!-- SUCCESS -->
        <div v-if="done" class="success">
          <div class="success-ic"><i class="fa-solid fa-circle-check"></i></div>
          <h2>You're in</h2>
          <p>You'll get an SMS when there's an urgent or pinned announcement. Standard network rates apply.</p>
          <p class="meta">You can opt out any time with a one-tap link in every SMS.</p>
          <button type="button" class="btn-primary" @click="close">Close</button>
        </div>

        <!-- FORM -->
        <template v-else>
          <div class="ic"><i class="fa-solid fa-bell"></i></div>
          <h2 id="alert-title">Get SMS alerts</h2>
          <p class="lead">Receive an SMS when the School posts an urgent or pinned announcement. No daily messages.</p>

          <form v-if="!otp.sent" @submit.prevent="sendCode" novalidate>
            <div class="field">
              <label for="alert-phone">Mobile number</label>
              <div class="phone-input">
                <span class="dial"><span class="flag"><span class="s1"></span><span class="s2"></span><span class="s3"></span></span>+233</span>
                <input id="alert-phone" v-model="phone" type="tel" inputmode="tel" autocomplete="tel" placeholder="024 123 4567" required />
              </div>
            </div>
            <div class="field">
              <label for="alert-label">Your name (optional)</label>
              <input id="alert-label" v-model="label" maxlength="80" placeholder="e.g. Mrs Mensah" />
            </div>
            <p v-if="otp.error" class="err">{{ otp.error }}</p>
            <button type="submit" class="btn-primary" :disabled="otp.sending || !phoneOk()">
              <i v-if="otp.sending" class="fa-solid fa-circle-notch fa-spin"></i>
              <i v-else class="fa-solid fa-paper-plane"></i>
              {{ otp.sending ? 'Sending…' : 'Send me a code' }}
            </button>
          </form>

          <form v-else @submit.prevent="verify" novalidate>
            <p class="step-note">
              {{ otp.simulated ? 'SMS is in test mode — use the code shown below.' : `We sent a 6-digit code to ${phone}.` }}
            </p>
            <div class="field">
              <label for="alert-code">6-digit code</label>
              <input id="alert-code" v-model="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="••••••" class="code-in" />
            </div>
            <p v-if="otp.devCode" class="dev-chip">Test code · {{ otp.devCode }}</p>
            <p v-if="otp.error" class="err">{{ otp.error }}</p>
            <div class="form-row">
              <button type="button" class="btn-ghost" @click="otp.sent = false; otp.error = ''">Change number</button>
              <button type="submit" class="btn-primary" :disabled="otp.verifying || code.length < 6">
                <i v-if="otp.verifying" class="fa-solid fa-circle-notch fa-spin"></i>
                <i v-else class="fa-solid fa-check"></i>
                Verify &amp; subscribe
              </button>
            </div>
            <button type="button" class="link-btn resend" :disabled="otp.cooldown > 0 || otp.sending" @click="sendCode">
              {{ otp.cooldown > 0 ? `Resend in ${otp.cooldown}s` : 'Resend code' }}
            </button>
          </form>

          <p class="fine">Message &amp; data rates may apply. Opt out via a one-tap link in every SMS.</p>
        </template>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.alert-backdrop { position: fixed; inset: 0; background: rgba(15,23,42,.55); backdrop-filter: blur(3px); z-index: 2000; }
.alert-modal { position: fixed; top: 50%; left: 50%; transform: translate(-50%, -50%); background: #fff; border-radius: 20px; padding: 32px 36px 24px; width: calc(100% - 40px); max-width: 440px; box-shadow: 0 30px 60px rgba(0,0,0,.3); z-index: 2001; }
.close-x { position: absolute; top: 14px; right: 14px; width: 32px; height: 32px; border-radius: 8px; border: 0; background: transparent; color: var(--nis-muted); cursor: pointer; font-size: 14px; }
.close-x:hover { background: #f1f5f9; color: var(--nis-navy); }
.ic, .success-ic { width: 60px; height: 60px; border-radius: 18px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; display: inline-grid; place-items: center; font-size: 26px; margin-bottom: 14px; box-shadow: 0 10px 22px rgba(27,47,134,.25); }
.success-ic { background: linear-gradient(135deg, #0e7a44, #065f34); box-shadow: 0 10px 22px rgba(14,122,68,.3); }
h2 { font-size: 22px; font-weight: 800; color: var(--nis-navy); margin: 0 0 6px; letter-spacing: -0.3px; }
.lead { font-size: 13px; color: var(--nis-muted); margin: 0 0 20px; line-height: 1.55; }
.step-note { font-size: 13px; color: var(--nis-muted); margin: 0 0 14px; line-height: 1.55; }

.field { margin-bottom: 14px; }
.field label { display: block; font-size: 11.5px; font-weight: 700; color: var(--nis-ink-2); text-transform: uppercase; letter-spacing: .5px; margin-bottom: 6px; }
.field input { width: 100%; height: 44px; padding: 0 12px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; font: inherit; font-size: 14px; color: var(--nis-ink); background: #fff; }
.field input:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }
.code-in { text-align: center; letter-spacing: 8px; font-size: 18px; font-weight: 800; font-family: ui-monospace, 'SF Mono', Consolas, monospace; }

.phone-input { display: flex; border: 1.5px solid var(--nis-line-2); border-radius: 10px; overflow: hidden; background: #fff; }
.phone-input:focus-within { border-color: var(--nis-royal); outline: 2px solid rgba(35,64,176,.2); }
.phone-input .dial { display: flex; align-items: center; gap: 8px; padding: 0 12px; background: #f1f5f9; color: var(--nis-ink-2); font-size: 13.5px; font-weight: 600; border-right: 1.5px solid var(--nis-line-2); }
.phone-input .flag { display: inline-flex; flex-direction: column; width: 18px; height: 12px; border-radius: 2px; overflow: hidden; }
.phone-input .flag .s1 { background: #ce1126; height: 4px; }
.phone-input .flag .s2 { background: #fcd116; height: 4px; }
.phone-input .flag .s3 { background: #006b3f; height: 4px; }
.phone-input input { border: 0; height: 42px; flex: 1; min-width: 0; padding: 0 12px; }
.phone-input input:focus { outline: none; }

.err { background: #fdecec; color: #c62828; font-size: 12.5px; padding: 8px 12px; border-radius: 8px; margin: 0 0 10px; font-weight: 600; }
.dev-chip { font-size: 11px; font-weight: 700; color: #b26a00; background: #fef3c7; padding: 4px 10px; border-radius: 6px; display: inline-block; margin-bottom: 10px; }

.form-row { display: flex; gap: 8px; }
.btn-primary { flex: 1; height: 44px; padding: 0 20px; border: 0; border-radius: 10px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; font: inherit; font-size: 14px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 8px; box-shadow: 0 8px 20px rgba(27,47,134,.25); }
.btn-primary:disabled { opacity: .5; cursor: not-allowed; box-shadow: none; }
.btn-ghost { height: 44px; padding: 0 16px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; background: #fff; color: var(--nis-ink-2); font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; }
.btn-ghost:hover { border-color: var(--nis-muted); color: var(--nis-navy); }
.link-btn { background: transparent; border: 0; font: inherit; font-size: 12.5px; color: var(--nis-royal); font-weight: 700; cursor: pointer; padding: 6px 0; }
.link-btn:disabled { color: var(--nis-muted); cursor: not-allowed; }
.link-btn:not(:disabled):hover { text-decoration: underline; }
.resend { display: block; text-align: center; margin: 10px auto 0; }

.success { text-align: center; padding: 10px 0 0; }
.success h2 { text-align: center; }
.success p { font-size: 14px; color: var(--nis-ink-2); line-height: 1.55; margin: 0 0 8px; }
.success p.meta { font-size: 12px; color: var(--nis-muted); margin-bottom: 20px; }

.fine { font-size: 11px; color: var(--nis-muted); text-align: center; margin: 14px 0 0; line-height: 1.5; }

.fade-enter-active, .fade-leave-active { transition: opacity .2s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
.pop-enter-active, .pop-leave-active { transition: transform .22s, opacity .22s; }
.pop-enter-from, .pop-leave-to { transform: translate(-50%, -40%) scale(.95); opacity: 0; }
</style>
