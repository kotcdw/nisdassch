<script setup lang="ts">
import { computed, ref, watchEffect } from 'vue'
import { RouterLink } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const KEY = 'nisdas.first-login-shown.v1'

const shown = ref(false)

// Show once per user. Any ordinary dismissal persists forever (per browser).
watchEffect(() => {
  if (!auth.user) { shown.value = false; return }
  const perUserKey = `${KEY}:${auth.user.id}`
  shown.value = !localStorage.getItem(perUserKey)
})

const title = computed(() => {
  const n = auth.user?.full_name?.split(' ')[0] || ''
  return n ? `Welcome to NISDAS, ${n}` : 'Welcome to NISDAS'
})

function dismiss() {
  if (auth.user) localStorage.setItem(`${KEY}:${auth.user.id}`, Date.now().toString())
  shown.value = false
}
</script>

<template>
  <Transition name="slide-down">
    <div v-if="shown" class="first-banner">
      <div class="inner">
        <div class="ic"><i class="fa-regular fa-hand"></i></div>
        <div class="txt">
          <strong>{{ title }}</strong>
          <span>Take two minutes to read the first-steps guide and get oriented.</span>
        </div>
        <div class="actions">
          <RouterLink to="/help#first-steps" class="cta" @click="dismiss">
            <i class="fa-solid fa-book-open"></i> First-steps guide
          </RouterLink>
          <button type="button" class="dismiss" @click="dismiss" aria-label="Dismiss">
            <i class="fa-solid fa-xmark"></i>
          </button>
        </div>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
.first-banner { position: sticky; top: 0; z-index: 30; background: linear-gradient(135deg, #0e7a44, #065f34); color: #fff; box-shadow: 0 6px 16px rgba(14,122,68,.22); }
.inner { max-width: 1120px; margin: 0 auto; padding: 10px 16px; display: flex; align-items: center; gap: 14px; }
.ic { width: 34px; height: 34px; border-radius: 10px; background: rgba(255,255,255,.18); display: grid; place-items: center; font-size: 15px; flex-shrink: 0; }
.txt { flex: 1; min-width: 0; }
.txt strong { display: block; font-size: 13.5px; font-weight: 800; letter-spacing: -0.2px; }
.txt span { display: block; font-size: 12.5px; opacity: .88; line-height: 1.4; }
.actions { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }
.cta { display: inline-flex; align-items: center; gap: 8px; font-size: 12.5px; font-weight: 800; color: #0e7a44; background: #fff; padding: 7px 14px; border-radius: 8px; text-decoration: none; transition: box-shadow .15s, transform .08s; }
.cta:hover { box-shadow: 0 6px 14px rgba(0,0,0,.12); }
.cta:active { transform: translateY(1px); }
.dismiss { width: 30px; height: 30px; border-radius: 8px; background: rgba(255,255,255,.14); color: #fff; border: 0; cursor: pointer; display: grid; place-items: center; font-size: 14px; }
.dismiss:hover { background: rgba(255,255,255,.24); }
.slide-down-enter-active, .slide-down-leave-active { transition: transform .25s ease, opacity .25s ease; }
.slide-down-enter-from, .slide-down-leave-to { transform: translateY(-100%); opacity: 0; }
@media (max-width: 640px) {
  .txt span { display: none; }
  .cta { padding: 6px 10px; }
}
</style>
