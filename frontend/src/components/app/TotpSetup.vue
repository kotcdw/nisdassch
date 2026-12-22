<script setup lang="ts">
/* Self-contained 2FA setup — NO third-party service.
   The TOTP secret and provisioning URI stay on the first-party origin.
   Users scan via their camera or copy the secret into their app manually;
   both authenticator apps and password managers accept manual entry. */
import { onMounted, ref } from 'vue'
import { api } from '@/lib/api'
import { errMsg } from '@/lib/toast'
import QRCode from 'qrcode'

interface Status { enabled: boolean; enrolled: boolean; last_used_at?: string | null; recovery_codes_left: number }

const status = ref<Status | null>(null)
const busy = ref(false)
const err = ref('')

const setup = ref<{ uri: string; secret: string } | null>(null)
const qrDataUrl = ref('')
const qrError = ref('')
const confirmCode = ref('')
const recoveryCodes = ref<string[] | null>(null)

const disableCode = ref('')
const askingDisable = ref(false)
const askingRegen = ref(false)
const copyOk = ref(false)

async function loadStatus() {
  try { status.value = (await api.get('/auth/totp/status/')).data } catch (e: any) { err.value = errMsg(e) }
}
onMounted(loadStatus)

async function beginSetup() {
  busy.value = true; err.value = ''; recoveryCodes.value = null; qrDataUrl.value = ''; qrError.value = ''
  try {
    setup.value = (await api.post('/auth/totp/setup/', {})).data
    if (setup.value?.uri) {
      try {
        qrDataUrl.value = await QRCode.toDataURL(setup.value.uri, {
          width: 220,
          margin: 1,
          errorCorrectionLevel: 'M',
          color: { dark: '#0f1f45', light: '#ffffff' },
        })
      } catch (_e) {
        qrError.value = 'QR code could not be generated — use the setup key below.'
      }
    }
  }
  catch (e: any) { err.value = errMsg(e, "We couldn't start 2FA setup.") }
  finally { busy.value = false }
}

async function confirm() {
  busy.value = true; err.value = ''
  try {
    const { data } = await api.post('/auth/totp/confirm/', { code: confirmCode.value.trim() })
    recoveryCodes.value = data.recovery_codes
    setup.value = null; confirmCode.value = ''; qrDataUrl.value = ''; qrError.value = ''
    await loadStatus()
  } catch (e: any) { err.value = errMsg(e, 'That code did not work.') }
  finally { busy.value = false }
}

async function disable() {
  busy.value = true; err.value = ''
  try {
    await api.post('/auth/totp/disable/', { code: disableCode.value.trim() })
    disableCode.value = ''; askingDisable.value = false; recoveryCodes.value = null
    await loadStatus()
  } catch (e: any) { err.value = errMsg(e, 'That code did not work.') }
  finally { busy.value = false }
}

async function regenerate() {
  busy.value = true; err.value = ''
  try {
    const { data } = await api.post('/auth/totp/recovery/regen/', { code: disableCode.value.trim() })
    recoveryCodes.value = data.recovery_codes
    disableCode.value = ''; askingRegen.value = false
    await loadStatus()
  } catch (e: any) { err.value = errMsg(e, 'That code did not work.') }
  finally { busy.value = false }
}

function copySecret() {
  if (!setup.value) return
  navigator.clipboard?.writeText(setup.value.secret).then(() => {
    copyOk.value = true
    setTimeout(() => (copyOk.value = false), 1500)
  })
}
function copyCodes() {
  if (!recoveryCodes.value) return
  navigator.clipboard?.writeText(recoveryCodes.value.join('\n'))
}
</script>

<template>
  <section class="totp-card">
    <header class="t-head">
      <div class="t-ic"><i class="fa-solid fa-shield-halved"></i></div>
      <div>
        <h3>Two-factor authentication</h3>
        <small>Extra protection against a leaked password.</small>
      </div>
      <span class="t-badge" :class="{ on: status?.enabled }">{{ status?.enabled ? 'Enabled' : 'Off' }}</span>
    </header>

    <p v-if="err" class="err">{{ err }}</p>

    <!-- OFF — show enroll button -->
    <template v-if="status && !status.enabled && !setup && !recoveryCodes">
      <p>Sign-in will require a 6-digit code from an authenticator app (Google Authenticator, 1Password, Authy, Microsoft Authenticator). Takes about one minute.</p>
      <button class="btn-primary" :disabled="busy" @click="beginSetup">
        <i v-if="busy" class="fa-solid fa-circle-notch fa-spin"></i>
        <i v-else class="fa-solid fa-key"></i>
        Set up 2FA
      </button>
    </template>

    <!-- SETUP STEP -->
    <template v-if="setup">
      <ol class="setup-steps">
        <li>Open your authenticator app.</li>
        <li>Choose <b>Add account → enter a setup key</b>.</li>
        <li>Type the account name (your email) and paste the secret below.</li>
        <li>Enter the 6-digit code the app shows to confirm.</li>
      </ol>
      <div class="secret-box">
        <div v-if="qrDataUrl" class="qr-panel">
          <img :src="qrDataUrl" alt="2FA QR code" width="180" height="180" />
          <p class="qr-hint">Scan this QR code with your authenticator app.<br/>Can't scan? Enter the setup key below instead.</p>
        </div>
        <p v-else-if="qrError" class="qr-err">{{ qrError }}</p>
        <div v-else class="qr-loading">Generating QR code…</div>
        <small>Account</small>
        <div class="val">{{ $attrs ? '' : '' }}{{ /* placeholder kept intentionally */ '' }}</div>
        <small>Setup key</small>
        <div class="val mono">
          <code>{{ setup.secret }}</code>
          <button type="button" class="mini" @click="copySecret">
            <i class="fa-regular" :class="copyOk ? 'fa-circle-check' : 'fa-copy'"></i>
            {{ copyOk ? 'Copied' : 'Copy' }}
          </button>
        </div>
        <a :href="setup.uri" class="mobile-link"><i class="fa-solid fa-mobile-screen-button"></i> On mobile · tap to open in your authenticator app</a>
      </div>
      <form @submit.prevent="confirm" class="confirm-row">
        <input v-model="confirmCode" maxlength="6" inputmode="numeric" autocomplete="one-time-code" placeholder="••••••" class="code-in" required />
        <button class="btn-primary" :disabled="busy || confirmCode.length < 6">
          <i v-if="busy" class="fa-solid fa-circle-notch fa-spin"></i>
          <i v-else class="fa-solid fa-check"></i>
          Confirm
        </button>
      </form>
    </template>

    <!-- RECOVERY CODES -->
    <div v-if="recoveryCodes" class="rc-box">
      <div class="rc-ic"><i class="fa-solid fa-life-ring"></i></div>
      <h4>Save your recovery codes</h4>
      <p>Each is one-time use. If you ever lose your phone, you can sign in with one of these instead of a code.</p>
      <ul class="rc-list">
        <li v-for="c in recoveryCodes" :key="c"><code>{{ c }}</code></li>
      </ul>
      <button type="button" class="btn-ghost" @click="copyCodes"><i class="fa-regular fa-copy"></i> Copy all to clipboard</button>
    </div>

    <!-- ON — manage -->
    <template v-if="status && status.enabled && !setup && !recoveryCodes">
      <dl class="t-stats">
        <div><dt>Status</dt><dd class="on">Active · {{ status.recovery_codes_left }} recovery codes remaining</dd></div>
        <div v-if="status.last_used_at"><dt>Last used</dt><dd>{{ new Date(status.last_used_at).toLocaleString() }}</dd></div>
      </dl>
      <div class="t-actions">
        <button class="btn-ghost" @click="askingRegen = true; askingDisable = false">Regenerate recovery codes</button>
        <button class="btn-danger" @click="askingDisable = true; askingRegen = false">Disable 2FA</button>
      </div>
      <form v-if="askingDisable || askingRegen" @submit.prevent="askingDisable ? disable() : regenerate()" class="confirm-row">
        <input v-model="disableCode" maxlength="11" inputmode="numeric" autocomplete="one-time-code" placeholder="6-digit code or recovery code" required class="code-in sm" />
        <button class="btn-primary" :disabled="busy || disableCode.length < 6">
          <i v-if="busy" class="fa-solid fa-circle-notch fa-spin"></i>
          <i v-else class="fa-solid fa-check"></i>
          Confirm
        </button>
      </form>
    </template>
  </section>
</template>

<style scoped>
.totp-card { background: #fff; border: 1px solid var(--nis-line); border-radius: 14px; padding: 24px 26px; margin-bottom: 20px; }
.t-head { display: flex; align-items: center; gap: 14px; margin-bottom: 16px; }
.t-ic { width: 44px; height: 44px; border-radius: 12px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; display: grid; place-items: center; font-size: 18px; flex-shrink: 0; }
.t-head h3 { margin: 0; font-size: 16px; font-weight: 800; color: var(--nis-navy); }
.t-head small { font-size: 12px; color: var(--nis-muted); }
.t-badge { margin-left: auto; font-size: 11px; font-weight: 800; letter-spacing: .5px; text-transform: uppercase; padding: 4px 10px; border-radius: 999px; background: #f1f5f9; color: var(--nis-muted); }
.t-badge.on { background: #dcfce7; color: #065f34; }
.totp-card p { font-size: 13px; color: var(--nis-ink-2); margin: 0 0 14px; line-height: 1.6; }
.err { background: #fdecec; color: #c62828; font-size: 12.5px; padding: 8px 12px; border-radius: 8px; font-weight: 600; margin-bottom: 10px; }
.btn-primary { height: 42px; padding: 0 20px; border: 0; border-radius: 10px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; font: inherit; font-size: 13.5px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; box-shadow: 0 6px 16px rgba(27,47,134,.2); }
.btn-primary:disabled { opacity: .5; cursor: not-allowed; }
.btn-ghost { height: 38px; padding: 0 14px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; background: #fff; color: var(--nis-ink-2); font: inherit; font-size: 12.5px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
.btn-ghost:hover { border-color: var(--nis-muted); }
.btn-danger { height: 38px; padding: 0 14px; border: 1.5px solid #fecaca; border-radius: 10px; background: #fff; color: #c62828; font: inherit; font-size: 12.5px; font-weight: 700; cursor: pointer; }
.btn-danger:hover { background: #fdecec; border-color: #c62828; }

.setup-steps { margin: 0 0 14px 20px; padding: 0; font-size: 13px; color: var(--nis-ink-2); line-height: 1.7; }
.setup-steps li { margin-bottom: 4px; }
.secret-box { background: #f8fafc; border: 1px solid var(--nis-line); border-radius: 12px; padding: 16px 18px; margin-bottom: 14px; }
.secret-box small { display: block; font-size: 10.5px; font-weight: 800; color: var(--nis-muted); text-transform: uppercase; letter-spacing: .5px; margin: 0 0 6px; }
.secret-box small + small { margin-top: 10px; }
.secret-box .val { font-size: 14px; color: var(--nis-ink); }
.secret-box .val.mono { display: flex; justify-content: space-between; gap: 10px; background: #fff; border: 1px solid var(--nis-line); border-radius: 8px; padding: 10px 12px; }
.secret-box code { font-family: ui-monospace, 'SF Mono', Consolas, monospace; font-size: 13.5px; letter-spacing: 1px; color: var(--nis-navy); word-break: break-all; }
.mini { background: transparent; border: 0; font: inherit; font-size: 12px; font-weight: 700; color: var(--nis-royal); cursor: pointer; display: inline-flex; align-items: center; gap: 4px; flex-shrink: 0; }
.mini:hover { text-decoration: underline; }
.mobile-link { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 700; color: var(--nis-royal); text-decoration: none; margin-top: 12px; }
.mobile-link:hover { text-decoration: underline; }

.confirm-row { display: flex; gap: 10px; margin-top: 12px; }
.code-in { flex: 1; height: 42px; padding: 0 14px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; font: inherit; font-size: 16px; font-weight: 700; letter-spacing: 6px; text-align: center; font-family: ui-monospace, 'SF Mono', Consolas, monospace; }
.code-in.sm { letter-spacing: 3px; font-size: 14px; }
.code-in:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }

.rc-box { background: #fff8e6; border: 1.5px solid #fde8b0; border-radius: 12px; padding: 20px; margin-top: 14px; text-align: center; }
.rc-ic { width: 44px; height: 44px; border-radius: 12px; background: #f59e0b; color: #fff; display: inline-grid; place-items: center; font-size: 20px; margin-bottom: 10px; }
.rc-box h4 { margin: 0 0 6px; font-size: 15px; font-weight: 800; color: var(--nis-navy); }
.rc-box p { color: var(--nis-ink-2); margin-bottom: 14px; }
.rc-list { list-style: none; padding: 0; margin: 0 0 14px; display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 6px; }
.rc-list li { padding: 8px 12px; background: #fff; border-radius: 8px; border: 1px solid #fde8b0; }
.rc-list code { font-family: ui-monospace, 'SF Mono', Consolas, monospace; font-size: 13px; font-weight: 700; color: var(--nis-navy); letter-spacing: 1px; }

.t-stats { margin: 0 0 14px; }
.t-stats > div { display: flex; gap: 10px; padding: 8px 0; border-bottom: 1px solid var(--nis-line); font-size: 13px; }
.t-stats > div:last-child { border-bottom: 0; }
.t-stats dt { font-weight: 700; color: var(--nis-muted); min-width: 110px; }
.t-stats dd { margin: 0; color: var(--nis-ink); }
.t-stats dd.on { color: #065f34; font-weight: 700; }
.t-actions { display: flex; gap: 10px; flex-wrap: wrap; }

.qr-panel { display: flex; flex-direction: column; align-items: center; gap: 10px; padding: 14px; background: #fff; border: 1px solid var(--nis-line); border-radius: 10px; margin-bottom: 14px; }
.qr-panel img { display: block; width: 180px; height: 180px; border-radius: 6px; }
.qr-hint { font-size: 12px; color: var(--nis-ink-2); line-height: 1.5; margin: 0; text-align: center; }
.qr-loading { padding: 70px 0; text-align: center; font-size: 12px; color: var(--nis-ink-2); margin-bottom: 14px; background: #f8fafc; border: 1px dashed var(--nis-line); border-radius: 10px; }
.qr-err { padding: 12px; text-align: center; font-size: 12px; color: #b45309; background: #fef3c7; border: 1px solid #fde68a; border-radius: 10px; margin: 0 0 14px; }
</style>
