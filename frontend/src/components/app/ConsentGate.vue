<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '@/lib/api'
import { useAuthStore } from '@/stores/auth'
import { errMsg } from '@/lib/toast'

const auth = useAuthStore()
const POLICY_VERSION = '2026-12'

const needsConsent = computed(() => {
  const u = auth.user as any
  if (!u) return false
  return !u.privacy_accepted_at || (u.privacy_accepted_version || '') !== POLICY_VERSION
})

const checked = ref(false)
const busy = ref(false)
const err = ref('')

async function accept() {
  if (!checked.value || busy.value) return
  busy.value = true; err.value = ''
  try {
    const r = await api.post('/auth/accept-policy/', { version: POLICY_VERSION })
    if (auth.user) {
      (auth.user as any).privacy_accepted_at = r.data.accepted_at
      ;(auth.user as any).privacy_accepted_version = r.data.version
    }
  } catch (e: any) {
    err.value = errMsg(e, 'Could not record your acceptance. Please try again.')
  } finally { busy.value = false }
}
</script>

<template>
  <Teleport to="body">
    <div v-if="needsConsent" class="consent-overlay" role="dialog" aria-modal="true" aria-labelledby="consent-title">
      <div class="consent-card">
        <div class="consent-ic"><i class="fa-solid fa-shield-halved"></i></div>
        <h2 id="consent-title">Welcome to NISDAS</h2>
        <p class="lead">Before you use the system, please read and accept the School's privacy notice and terms of service.</p>

        <div class="consent-points">
          <div class="pt">
            <i class="fa-solid fa-lock"></i>
            <div>
              <b>Your data is handled with care.</b>
              <p>We collect what's needed to run the School. Access is role-based. Passwords are hashed and never readable.</p>
            </div>
          </div>
          <div class="pt">
            <i class="fa-regular fa-eye"></i>
            <div>
              <b>You can see what we hold.</b>
              <p>You can view and correct your personal information, or ask the administrator to remove data we no longer need.</p>
            </div>
          </div>
          <div class="pt">
            <i class="fa-solid fa-envelope"></i>
            <div>
              <b>School messages to you.</b>
              <p>The School may send you SMS and email about fees, attendance and notices. Standard network charges may apply.</p>
            </div>
          </div>
        </div>

        <label class="consent-accept">
          <input type="checkbox" v-model="checked" />
          <span>I have read and accept the <RouterLink to="/privacy#overview" target="_blank">Privacy notice</RouterLink> and <RouterLink to="/terms#acceptable" target="_blank">Terms of service</RouterLink>.</span>
        </label>

        <p v-if="err" class="consent-err">{{ err }}</p>

        <div class="consent-actions">
          <button type="button" class="btn-accept" :disabled="!checked || busy" @click="accept">
            <i v-if="busy" class="fa-solid fa-circle-notch fa-spin"></i>
            <i v-else class="fa-solid fa-check"></i>
            {{ busy ? 'Saving…' : 'Accept and continue' }}
          </button>
          <button type="button" class="btn-logout" @click="auth.logout" :disabled="busy">Not now · Sign out</button>
        </div>
        <RouterLink to="/help#roles" target="_blank" class="consent-help">New here? Read the quick-start guide →</RouterLink>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.consent-overlay { position: fixed; inset: 0; background: rgba(15,23,42,.55); backdrop-filter: blur(3px); z-index: 2000; display: grid; place-items: center; padding: 20px; }
.consent-card { width: 100%; max-width: 520px; background: #fff; border-radius: 20px; padding: 32px 36px 28px; box-shadow: 0 30px 60px rgba(0,0,0,.25); }
.consent-ic { width: 60px; height: 60px; border-radius: 18px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; display: grid; place-items: center; font-size: 26px; margin-bottom: 14px; box-shadow: 0 10px 24px rgba(27,47,134,.3); }
h2 { font-size: 22px; font-weight: 800; color: var(--nis-navy); margin: 0 0 6px; letter-spacing: -0.3px; }
.lead { font-size: 13px; color: var(--nis-muted); margin: 0 0 20px; line-height: 1.55; }
.consent-points { display: flex; flex-direction: column; gap: 14px; margin-bottom: 20px; }
.pt { display: flex; gap: 12px; align-items: flex-start; }
.pt > i { width: 36px; height: 36px; border-radius: 10px; background: #e0e7ff; color: var(--nis-royal); display: grid; place-items: center; font-size: 14px; flex-shrink: 0; }
.pt b { display: block; font-size: 13px; color: var(--nis-ink); font-weight: 700; margin-bottom: 2px; }
.pt p { font-size: 12.5px; color: var(--nis-muted); line-height: 1.5; margin: 0; }
.consent-accept { display: flex; gap: 10px; align-items: flex-start; font-size: 13px; color: var(--nis-ink); padding: 12px 14px; background: #f1f5f9; border-radius: 10px; margin-bottom: 12px; cursor: pointer; }
.consent-accept input { margin-top: 2px; width: 16px; height: 16px; cursor: pointer; }
.consent-accept a { color: var(--nis-royal); text-decoration: none; font-weight: 700; }
.consent-accept a:hover { text-decoration: underline; }
.consent-err { background: #fdecec; color: #c62828; font-size: 12px; padding: 8px 12px; border-radius: 8px; margin: 0 0 12px; }
.consent-actions { display: flex; gap: 10px; }
.btn-accept { flex: 1; height: 44px; border: 0; border-radius: 10px; background: linear-gradient(135deg, #0e7a44, #065f34); color: #fff; font: inherit; font-size: 14px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 8px; box-shadow: 0 8px 20px rgba(14,122,68,.22); }
.btn-accept:disabled { opacity: .5; cursor: not-allowed; }
.btn-logout { height: 44px; padding: 0 16px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; background: #fff; color: var(--nis-ink-2); font: inherit; font-size: 13px; font-weight: 700; cursor: pointer; }
.btn-logout:hover:not(:disabled) { border-color: var(--nis-muted); }
.btn-logout:disabled { opacity: .5; cursor: not-allowed; }

.consent-help { display: block; text-align: center; margin-top: 14px; font-size: 12px; color: var(--nis-muted); text-decoration: none; font-weight: 600; }
.consent-help:hover { color: var(--nis-royal); }
</style>
