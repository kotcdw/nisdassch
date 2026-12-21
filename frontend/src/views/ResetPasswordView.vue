<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { api } from '@/lib/api'
import { errMsg } from '@/lib/toast'

const route = useRoute(); const router = useRouter()
const uid = String(route.query.uid || '')
const token = String(route.query.token || '')
const pw1 = ref(''); const pw2 = ref('')
const show1 = ref(false); const show2 = ref(false)
const busy = ref(false)
const err = ref('')
const done = ref(false)

const strength = computed(() => {
  const p = pw1.value
  let score = 0
  if (p.length >= 8) score++
  if (p.length >= 12) score++
  if (/[A-Z]/.test(p) && /[a-z]/.test(p)) score++
  if (/\d/.test(p)) score++
  if (/[^\w\s]/.test(p)) score++
  return Math.min(score, 4)
})
const strengthLabel = computed(() => ['', 'Weak', 'Fair', 'Good', 'Strong'][strength.value])
const canSubmit = computed(() => uid && token && pw1.value.length >= 8 && pw1.value === pw2.value && !busy.value)

async function submit() {
  if (!canSubmit.value) return
  busy.value = true; err.value = ''
  try {
    await api.post('/auth/password-reset/confirm/', { uid, token, new_password: pw1.value })
    done.value = true
    setTimeout(() => router.push({ path: '/' }), 3000)
  } catch (e: any) {
    err.value = e?.response?.data?.detail || errMsg(e, 'Could not reset the password.')
  } finally { busy.value = false }
}
</script>

<template>
  <div class="auth-shell">
    <aside class="brand">
      <div class="brand-top">
        <div class="logo-badge"><i class="fa-solid fa-graduation-cap"></i></div>
        <span class="brand-name">NISDAS</span>
      </div>
      <div class="brand-mid">
        <h2>Set a new password</h2>
        <p>Pick something you'll remember but no one else can guess — at least 8 characters, with a mix of letters and numbers.</p>
      </div>
      <div class="brand-bottom"><small>Naylor International S.D.A School</small></div>
    </aside>

    <section class="form-side">
      <div class="form-card">
        <template v-if="!done">
          <h1>Choose a new password</h1>
          <p class="sub">After you save, you'll be sent back to the sign-in page.</p>

          <div v-if="!uid || !token" class="err">
            This reset link is broken or missing details. Ask for a new one from the <RouterLink to="/forgot-password">Forgot password</RouterLink> page.
          </div>

          <form v-else @submit.prevent="submit" novalidate>
            <label class="field">
              <span>New password</span>
              <div class="input-wrap">
                <i class="fa-solid fa-lock"></i>
                <input v-model="pw1" :type="show1 ? 'text' : 'password'" minlength="8" required autocomplete="new-password" autofocus placeholder="At least 8 characters" />
                <button type="button" class="eye" @click="show1 = !show1" :title="show1 ? 'Hide' : 'Show'">
                  <i class="fa-solid" :class="show1 ? 'fa-eye-slash' : 'fa-eye'"></i>
                </button>
              </div>
            </label>

            <div v-if="pw1" class="strength">
              <div class="bar"><span :class="'s' + strength" :style="{ width: (strength * 25) + '%' }"></span></div>
              <small :class="'s' + strength">{{ strengthLabel }}</small>
            </div>

            <label class="field">
              <span>Confirm new password</span>
              <div class="input-wrap">
                <i class="fa-solid fa-lock"></i>
                <input v-model="pw2" :type="show2 ? 'text' : 'password'" minlength="8" required autocomplete="new-password" placeholder="Type it again" />
                <button type="button" class="eye" @click="show2 = !show2" :title="show2 ? 'Hide' : 'Show'">
                  <i class="fa-solid" :class="show2 ? 'fa-eye-slash' : 'fa-eye'"></i>
                </button>
              </div>
            </label>
            <small v-if="pw2 && pw1 !== pw2" class="mismatch">Passwords don't match yet.</small>

            <p v-if="err" class="err">{{ err }}</p>

            <button type="submit" class="submit" :disabled="!canSubmit">
              <i v-if="busy" class="fa-solid fa-circle-notch fa-spin"></i>
              <i v-else class="fa-solid fa-check"></i>
              {{ busy ? 'Saving…' : 'Save new password' }}
            </button>
          </form>
        </template>

        <div v-else class="done">
          <div class="done-ic"><i class="fa-solid fa-circle-check"></i></div>
          <h1>Password updated</h1>
          <p class="sub">Taking you back to the sign-in page…</p>
          <RouterLink to="/" class="submit"><i class="fa-solid fa-arrow-right"></i> Sign in now</RouterLink>
        </div>
      </div>
      <footer class="fine-print">© {{ new Date().getFullYear() }} NISDAS · <RouterLink to="/privacy#rights">Privacy</RouterLink> · <RouterLink to="/terms#account">Terms</RouterLink></footer>
    </section>
  </div>
</template>

<style scoped>
.auth-shell { min-height: 100vh; display: grid; grid-template-columns: 1fr 1.1fr; background: #eef2f8; }
.brand { background: linear-gradient(135deg, #0f1740 0%, #1b2f86 55%, #2340b0 100%); color: #fff; padding: 40px 48px; display: flex; flex-direction: column; justify-content: space-between; position: relative; overflow: hidden; }
.brand::before { content: ''; position: absolute; right: -80px; top: -80px; width: 360px; height: 360px; background: radial-gradient(circle, rgba(255,255,255,.14), transparent 70%); border-radius: 50%; }
.brand::after  { content: ''; position: absolute; left: -100px; bottom: -100px; width: 380px; height: 380px; background: radial-gradient(circle, rgba(0,163,138,.28), transparent 70%); border-radius: 50%; }
.brand-top { display: flex; align-items: center; gap: 12px; position: relative; z-index: 1; }
.logo-badge { width: 42px; height: 42px; border-radius: 12px; background: #fff; color: #1b2f86; display: grid; place-items: center; font-size: 18px; box-shadow: 0 8px 20px rgba(0,0,0,.2); }
.brand-name { font-size: 17px; font-weight: 800; letter-spacing: .5px; }
.brand-mid { position: relative; z-index: 1; max-width: 420px; }
.brand-mid h2 { font-size: 30px; font-weight: 800; margin: 0 0 12px; letter-spacing: -0.5px; line-height: 1.15; }
.brand-mid p { font-size: 15px; opacity: .85; line-height: 1.55; margin: 0; }
.brand-bottom small { opacity: .6; font-size: 12px; letter-spacing: .5px; text-transform: uppercase; font-weight: 700; }

.form-side { display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 40px 32px; }
.form-card { width: 100%; max-width: 420px; background: #fff; border-radius: 18px; padding: 32px 36px 28px; box-shadow: 0 20px 50px rgba(15,23,42,.08); }
h1 { font-size: 22px; font-weight: 800; color: var(--nis-navy); margin: 0 0 6px; letter-spacing: -0.3px; }
.sub { font-size: 13px; color: var(--nis-muted); margin: 0 0 18px; line-height: 1.5; }

.field { display: block; margin-bottom: 12px; }
.field span { display: block; font-size: 11.5px; font-weight: 700; color: var(--nis-ink-2); margin-bottom: 6px; }
.input-wrap { position: relative; }
.input-wrap > i { position: absolute; left: 12px; top: 50%; transform: translateY(-50%); color: var(--nis-muted); font-size: 13px; }
.input-wrap input { width: 100%; height: 42px; padding: 0 44px 0 36px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; font: inherit; font-size: 14px; color: var(--nis-ink); background: #fff; }
.input-wrap input:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }
.eye { position: absolute; right: 6px; top: 50%; transform: translateY(-50%); background: transparent; border: 0; width: 32px; height: 32px; border-radius: 8px; color: var(--nis-muted); cursor: pointer; }
.eye:hover { color: var(--nis-navy); background: #f1f5f9; }

.strength { display: flex; align-items: center; gap: 10px; margin: -4px 0 10px; }
.strength .bar { flex: 1; height: 5px; background: #e5e7eb; border-radius: 3px; overflow: hidden; }
.strength .bar span { display: block; height: 100%; transition: width .2s, background .2s; }
.strength .bar span.s1, .strength small.s1 { background: #c62828; color: #c62828; }
.strength .bar span.s2, .strength small.s2 { background: #b26a00; color: #b26a00; }
.strength .bar span.s3, .strength small.s3 { background: #0e7a44; color: #0e7a44; }
.strength .bar span.s4, .strength small.s4 { background: #065f34; color: #065f34; }
.strength small { font-size: 11px; font-weight: 800; letter-spacing: .3px; text-transform: uppercase; }

.mismatch { display: block; color: #b26a00; font-size: 11.5px; margin: -4px 0 8px; }
.err { background: #fdecec; color: #c62828; font-size: 12px; padding: 8px 12px; border-radius: 8px; margin: 0 0 12px; }
.err a { color: #c62828; font-weight: 700; }

.submit { width: 100%; height: 44px; border: 0; border-radius: 10px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; font: inherit; font-size: 14px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 8px; box-shadow: 0 8px 20px rgba(27,47,134,.25); margin-top: 6px; text-decoration: none; }
.submit:hover:not(:disabled) { box-shadow: 0 10px 24px rgba(27,47,134,.32); }
.submit:disabled { opacity: .5; cursor: not-allowed; }

.done { text-align: center; }
.done-ic { width: 72px; height: 72px; border-radius: 22px; background: #dcfce7; color: #065f34; display: inline-grid; place-items: center; font-size: 32px; margin-bottom: 14px; }
.done h1 { text-align: center; }
.done .sub { text-align: center; margin-bottom: 22px; }

.fine-print { margin-top: 20px; font-size: 11.5px; color: var(--nis-muted); text-align: center; }
.fine-print a { color: var(--nis-muted); text-decoration: none; }

@media (max-width: 900px) {
  .auth-shell { grid-template-columns: 1fr; }
  .brand { padding: 24px 24px 28px; min-height: 180px; }
  .brand-mid h2 { font-size: 22px; }
  .form-side { padding: 24px 16px; }
}
</style>
