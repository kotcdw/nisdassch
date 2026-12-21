<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRoute, RouterLink } from 'vue-router'
import { api } from '@/lib/api'
import PublicHeader from '@/components/public/PublicHeader.vue'

const route = useRoute()
const q = reactive({ ref: typeof route.query.ref === 'string' ? route.query.ref : '', phone: '' })
const loading = ref(false)
const error = ref('')
const result = ref<any>(null)

async function lookup() {
  if (!q.ref.trim() || !q.phone.trim()) { error.value = 'Enter your reference and the phone number you applied with.'; return }
  loading.value = true; error.value = ''; result.value = null
  try {
    const { data } = await api.get('/public/apply/status/', { params: { ref: q.ref.trim(), phone: q.phone.trim() } })
    result.value = data
  } catch (e: any) {
    error.value = e?.response?.data?.detail || 'We could not look that up right now. Please try again.'
  } finally { loading.value = false }
}
onMounted(() => { if (q.ref) document.querySelector<HTMLInputElement>('#phone')?.focus() })
const fmt = (s: string) => new Date(s).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
</script>

<template>
  <div class="st">
    <PublicHeader back="/apply" back-label="Apply" />
    <main class="st-main">
      <div class="st-grid">
        <section class="ui-card look">
          <span class="ui-eyebrow">Admissions</span>
          <h1 class="ui-h1">Track your application</h1>
          <p class="ui-lead">Enter the reference from your confirmation and the phone number you applied with.</p>
          <form class="look-form" @submit.prevent="lookup" novalidate>
            <div class="ui-field">
              <label class="ui-label" for="ref">Reference</label>
              <input id="ref" class="ui-input mono" v-model="q.ref" placeholder="ENQ-00012" autocomplete="off" />
            </div>
            <div class="ui-field">
              <label class="ui-label" for="phone">Phone number</label>
              <input id="phone" class="ui-input" v-model="q.phone" type="tel" inputmode="tel" placeholder="024 123 4567" />
            </div>
            <Transition name="grow"><div v-if="error" class="ui-alert ui-alert-danger">{{ error }}</div></Transition>
            <button type="submit" class="ui-btn ui-btn-primary" :disabled="loading"><span v-if="loading" class="ui-spin"></span><template v-else>Check status</template></button>
          </form>
          <p class="ui-hint">Lost your reference? Call the admissions office, Mon – Fri 7:00 AM – 4:00 PM.</p>
        </section>

        <Transition name="grow">
          <section v-if="result" class="ui-card res">
            <header class="res-head">
              <div>
                <span class="ui-badge" :class="result.terminal ? 'ui-badge-grey' : 'ui-badge-green'">{{ result.status_label }}</span>
                <h2 class="ui-h2 res-title">{{ result.student }}<span class="muted" v-if="result.desired_class"> · {{ result.desired_class }}</span></h2>
                <p class="ui-hint">{{ result.reference }} · submitted {{ fmt(result.submitted_at) }} · updated {{ fmt(result.updated_at) }}</p>
              </div>
            </header>
            <p class="res-desc">{{ result.status_description }}</p>
            <ol class="tl" v-if="!result.terminal">
              <li v-for="t in result.timeline" :key="t.key" :class="{ done: t.done, cur: t.current }">
                <span class="dot"><svg v-if="t.done && !t.current" viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg></span>
                <span class="lbl">{{ t.label }}</span>
              </li>
            </ol>
            <div class="res-foot">
              <RouterLink to="/" class="ui-btn ui-btn-ghost">Home</RouterLink>
            </div>
          </section>
        </Transition>
      </div>
    </main>
  </div>
</template>

<style scoped>
.st { min-height:100vh; display:flex; flex-direction:column; background:var(--nis-bg); font-family:var(--nis-font-body); color:var(--nis-ink); }
.st-main { width:100%; max-width:1080px; margin:0 auto; padding:clamp(20px, 4vh, 48px) 24px; flex:1; }
.st-grid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:24px; align-items:start; }
.look { padding:32px; display:flex; flex-direction:column; gap:10px; }
.look .ui-h1 { font-size:30px; } .look .ui-lead { margin-bottom:8px; }
.look-form { display:flex; flex-direction:column; gap:14px; margin-bottom:10px; }
.mono { font-family:var(--nis-font-mono); letter-spacing:1px; text-transform:uppercase; }
.res { padding:28px 32px; display:flex; flex-direction:column; gap:14px; }
.res-title { font-size:22px; margin-top:8px; } .muted { color:var(--nis-muted); font-weight:500; }
.res-desc { color:var(--nis-ink-2); line-height:1.55; }
.tl { display:flex; flex-direction:column; gap:0; margin-top:6px; }
.tl li { display:flex; gap:14px; align-items:center; position:relative; padding:8px 0; }
.tl li + li::before { content:""; position:absolute; left:11px; top:-10px; height:18px; width:2px; background:var(--nis-line); }
.tl li.done + li::before { background:var(--nis-green); }
.dot { width:24px; height:24px; border-radius:50%; border:2px solid var(--nis-line-2); display:grid; place-items:center; color:#fff; background:#fff; flex-shrink:0; }
.tl li.done .dot { background:var(--nis-green); border-color:var(--nis-green); }
.tl li.cur .dot { background:#fff; border-color:var(--nis-royal); box-shadow:0 0 0 4px rgba(35,64,176,.16); }
.lbl { font-size:14.5px; color:var(--nis-muted); } .tl li.done .lbl { color:var(--nis-ink); font-weight:600; } .tl li.cur .lbl { color:var(--nis-royal); font-weight:800; }
.res-foot { margin-top:6px; display:flex; justify-content:flex-end; }
.grow-enter-active,.grow-leave-active{transition:opacity .25s, transform .25s} .grow-enter-from,.grow-leave-to{opacity:0; transform:translateY(6px)}
@media (max-width: 860px) { .st-grid { grid-template-columns:1fr; } .look, .res { padding:22px 20px; } }
</style>
