<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '@/lib/api'
import { errMsg } from '@/lib/toast'

const email = ref('')
const busy = ref(false)
const sent = ref(false)
const err = ref('')

async function submit() {
  if (!email.value.trim() || busy.value) return
  busy.value = true; err.value = ''
  try {
    await api.post('/auth/password-reset/', { email: email.value.trim() })
    sent.value = true
  } catch (e: any) {
    if (e?.response?.status === 429) err.value = 'Too many attempts. Try again in an hour.'
    else err.value = errMsg(e, 'Could not send the reset email right now.')
  } finally { busy.value = false }
}
</script>

<template>
  <div class="auth-shell">
    <!-- Left: brand panel -->
    <aside class="brand">
      <div class="brand-top">
        <div class="logo-badge"><i class="fa-solid fa-graduation-cap"></i></div>
        <span class="brand-name">NISDAS</span>
      </div>
      <div class="brand-mid">
        <h2>Forgot your password?</h2>
        <p>Enter the email on your account and we'll send you a secure link to set a new one.</p>
      </div>
      <div class="brand-bottom">
        <small>Naylor International S.D.A School</small>
      </div>
    </aside>

    <!-- Right: form -->
    <section class="form-side">
      <div class="form-card">
        <RouterLink to="/" class="back-link"><i class="fa-solid fa-arrow-left"></i> Back to sign in</RouterLink>

        <template v-if="!sent">
          <h1>Reset your password</h1>
          <p class="sub">We'll email you a link to set a new password. The link is good for 24 hours.</p>

          <form @submit.prevent="submit" novalidate>
            <label class="field">
              <span>Email address</span>
              <div class="input-wrap">
                <i class="fa-regular fa-envelope"></i>
                <input v-model="email" type="email" required placeholder="you@school.edu.gh" autocomplete="email" autofocus />
              </div>
            </label>

            <p v-if="err" class="err">{{ err }}</p>

            <button type="submit" class="submit" :disabled="busy || !email.trim()">
              <i v-if="busy" class="fa-solid fa-circle-notch fa-spin"></i>
              <i v-else class="fa-solid fa-paper-plane"></i>
              {{ busy ? 'Sending…' : 'Send reset link' }}
            </button>
          </form>

          <div class="foot">
            Remembered it? <RouterLink to="/">Sign in</RouterLink>
          </div>
        </template>

        <template v-else>
          <div class="done">
            <div class="done-ic"><i class="fa-solid fa-envelope-circle-check"></i></div>
            <h1>Check your inbox</h1>
            <p class="sub">If <b>{{ email }}</b> is on our records, we've sent a reset link. It's good for 24 hours. Check your spam folder if you don't see it in a few minutes.</p>
            <RouterLink to="/" class="submit secondary"><i class="fa-solid fa-arrow-right"></i> Back to sign in</RouterLink>
            <button type="button" class="link" @click="sent = false">Didn't get it? Try again</button>
          </div>
        </template>
      </div>

      <footer class="fine-print">
        © {{ new Date().getFullYear() }} NISDAS · <RouterLink to="/privacy#rights">Privacy</RouterLink> · <RouterLink to="/terms#account">Terms</RouterLink>
      </footer>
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
.brand-bottom { position: relative; z-index: 1; }
.brand-bottom small { opacity: .6; font-size: 12px; letter-spacing: .5px; text-transform: uppercase; font-weight: 700; }

.form-side { display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 40px 32px; }
.form-card { width: 100%; max-width: 420px; background: #fff; border-radius: 18px; padding: 32px 36px 28px; box-shadow: 0 20px 50px rgba(15,23,42,.08); }
.back-link { font-size: 12.5px; color: var(--nis-muted); text-decoration: none; display: inline-flex; align-items: center; gap: 6px; margin-bottom: 18px; }
.back-link:hover { color: var(--nis-navy); }
h1 { font-size: 22px; font-weight: 800; color: var(--nis-navy); margin: 0 0 6px; letter-spacing: -0.3px; }
.sub { font-size: 13px; color: var(--nis-muted); margin: 0 0 22px; line-height: 1.5; }

.field { display: block; margin-bottom: 14px; }
.field span { display: block; font-size: 11.5px; font-weight: 700; color: var(--nis-ink-2); margin-bottom: 6px; }
.input-wrap { position: relative; }
.input-wrap i { position: absolute; left: 12px; top: 50%; transform: translateY(-50%); color: var(--nis-muted); font-size: 13px; }
.input-wrap input { width: 100%; height: 42px; padding: 0 12px 0 36px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; font: inherit; font-size: 14px; color: var(--nis-ink); background: #fff; }
.input-wrap input:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }

.err { background: #fdecec; color: #c62828; font-size: 12px; padding: 8px 12px; border-radius: 8px; margin: 0 0 12px; }

.submit { width: 100%; height: 44px; border: 0; border-radius: 10px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; font: inherit; font-size: 14px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 8px; box-shadow: 0 8px 20px rgba(27,47,134,.25); margin-top: 4px; text-decoration: none; }
.submit:hover:not(:disabled) { box-shadow: 0 10px 24px rgba(27,47,134,.32); }
.submit:disabled { opacity: .5; cursor: not-allowed; }
.submit.secondary { background: linear-gradient(135deg, #0e7a44, #065f34); box-shadow: 0 8px 20px rgba(14,122,68,.22); }

.foot { text-align: center; margin-top: 18px; font-size: 13px; color: var(--nis-muted); }
.foot a { color: var(--nis-royal); font-weight: 700; text-decoration: none; }
.foot a:hover { text-decoration: underline; }

.done { text-align: center; }
.done-ic { width: 72px; height: 72px; border-radius: 22px; background: #dcfce7; color: #065f34; display: inline-grid; place-items: center; font-size: 32px; margin-bottom: 14px; }
.done h1 { text-align: center; }
.done .sub { text-align: center; margin-bottom: 22px; }
.done .submit { margin-bottom: 8px; }
.link { background: transparent; border: 0; font: inherit; font-size: 12.5px; color: var(--nis-royal); font-weight: 700; cursor: pointer; margin-top: 6px; }
.link:hover { text-decoration: underline; }

.fine-print { margin-top: 20px; font-size: 11.5px; color: var(--nis-muted); text-align: center; }
.fine-print a { color: var(--nis-muted); text-decoration: none; }
.fine-print a:hover { color: var(--nis-navy); }

@media (max-width: 900px) {
  .auth-shell { grid-template-columns: 1fr; }
  .brand { padding: 24px 24px 28px; min-height: 180px; }
  .brand-mid h2 { font-size: 22px; }
  .brand-mid p { font-size: 13px; }
  .form-side { padding: 24px 16px; }
}
</style>
