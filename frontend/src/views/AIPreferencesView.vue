<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/lib/api'
import { useToast, errMsg } from '@/lib/toast'

const router = useRouter()
const toast = useToast()
const loading = ref(true)
const saving = ref(false)
const providerReady = ref(false)
const providerName = ref('')
const modelName = ref('')

const form = reactive({
  pedagogical_style: '',
  favourite_tlms: '',
  default_duration: '60 min',
  preferred_variant_count: 1,
  default_preset: '',
})

const styleOptions = [
  { v: 'inquiry-led',         l: 'Inquiry-led',         s: 'Start with a question, let pupils investigate.' },
  { v: 'direct-instruction',  l: 'Direct instruction',  s: 'I-Do / We-Do / You-Do teacher-centred.' },
  { v: 'communicative',       l: 'Communicative',       s: 'Pair work, group tasks, presentations.' },
  { v: 'narrative',           l: 'Narrative / story',   s: 'Build the lesson around a story or example.' },
  { v: 'mix',                 l: 'Mixed',               s: 'Pick per subject, no fixed rule.' },
]

const durationOptions = ['30 min', '40 min', '60 min', '70 min', '80 min', '90 min']

onMounted(async () => {
  try {
    const [p, hub] = await Promise.all([
      api.get('/ai/teacher-profile/'),
      api.get('/ai/hub/').catch(() => ({ data: { provider: {} } })),
    ])
    Object.assign(form, p.data)
    const prov = hub.data?.provider || {}
    providerReady.value = !!prov.ready
    providerName.value = prov.name || ''
    modelName.value = prov.model || ''
  } catch (e) { toast.error(errMsg(e, 'Could not load your preferences.')) }
  finally { loading.value = false }
})

async function save() {
  saving.value = true
  try {
    await api.patch('/ai/teacher-profile/', { ...form })
    toast.success('Preferences saved.')
    router.push('/ai')
  } catch (e) { toast.error(errMsg(e, 'Could not save.')) } finally { saving.value = false }
}
</script>

<template>
  <div class="pref-page">
    <header class="pref-top">
      <router-link to="/ai" class="back" title="Back to AI Hub">
        <i class="fa-solid fa-arrow-left"></i>
      </router-link>
      <h1>SIONAI preferences</h1>
      <span class="grow"></span>
      <span v-if="providerReady" class="status"><span class="dot"></span> {{ modelName }} · ready</span>
      <span v-else class="status off"><span class="dot"></span> Templates only</span>
    </header>

    <div v-if="loading" class="hint">Loading your preferences…</div>

    <form v-else class="grid" @submit.prevent="save">
      <section class="card">
        <h2>Pedagogy</h2>
        <div class="style-grid">
          <label v-for="s in styleOptions" :key="s.v" class="style-card" :class="{ on: form.pedagogical_style === s.v }">
            <input type="radio" :value="s.v" v-model="form.pedagogical_style" />
            <div>
              <b>{{ s.l }}</b>
              <small>{{ s.s }}</small>
            </div>
            <i class="fa-solid fa-check"></i>
          </label>
        </div>
      </section>

      <section class="card">
        <h2>Favourite teaching / learning materials</h2>
        <textarea v-model="form.favourite_tlms" rows="4"
          placeholder="One per line: chalk, fraction strips, mango, Ghana map, 2× A4 sheets per pair, YouTube clip on the water cycle…"></textarea>
      </section>

      <section class="card narrow">
        <h2>Default drafts</h2>
        <div class="seg">
          <button type="button" v-for="n in [1,2,3]" :key="n" class="seg-btn"
            :class="{ on: form.preferred_variant_count === n }" @click="form.preferred_variant_count = n">
            {{ n }} draft<span v-if="n>1">s</span>
          </button>
        </div>
      </section>

      <section class="card narrow">
        <h2>Default lesson duration</h2>
        <div class="seg">
          <button type="button" v-for="d in durationOptions" :key="d" class="seg-btn"
            :class="{ on: form.default_duration === d }" @click="form.default_duration = d">
            {{ d }}
          </button>
        </div>
      </section>

      <footer class="foot">
        <button type="button" class="btn ghost" @click="router.push('/ai')">Cancel</button>
        <button type="submit" class="btn primary" :disabled="saving">
          <i v-if="saving" class="fa-solid fa-circle-notch fa-spin"></i>
          <i v-else class="fa-solid fa-check"></i>
          {{ saving ? 'Saving…' : 'Save preferences' }}
        </button>
      </footer>
    </form>
  </div>
</template>

<style scoped>
.pref-page { display: flex; flex-direction: column; gap: 14px; }
.pref-top { display: flex; align-items: center; gap: 14px; padding: 2px 0; }
.back { width: 34px; height: 34px; border-radius: 10px; border: 1.5px solid var(--nis-line-2); background: #fff; color: var(--nis-navy); display: grid; place-items: center; cursor: pointer; text-decoration: none; }
.back:hover { border-color: var(--nis-royal); color: var(--nis-royal); }
h1 { font-size: 22px; font-weight: 800; color: var(--nis-navy); margin: 0; letter-spacing: -0.3px; }
.grow { flex: 1; }
.status { display: inline-flex; align-items: center; gap: 6px; background: #dcfce7; color: #065f34; padding: 4px 10px; border-radius: 999px; font-size: 10.5px; font-weight: 700; }
.status.off { background: #fff4e0; color: #b26a00; }
.status .dot { width: 6px; height: 6px; border-radius: 50%; background: #10b981; }
.status.off .dot { background: #fcd34d; }

.hint { padding: 40px; text-align: center; color: var(--nis-muted); }

.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.card { background: #fff; border: 1px solid var(--nis-line); border-radius: 14px; padding: 16px 18px; grid-column: span 2; }
.card.narrow { grid-column: span 1; }
.card h2 { font-size: 12.5px; font-weight: 800; color: var(--nis-navy); margin: 0 0 10px; letter-spacing: -0.2px; }

.style-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; }
.style-card { position: relative; background: #fafbff; border: 1.5px solid var(--nis-line); border-radius: 10px; padding: 12px 14px 12px 14px; cursor: pointer; display: flex; align-items: center; gap: 10px; }
.style-card input { position: absolute; opacity: 0; pointer-events: none; }
.style-card b { display: block; font-size: 12.5px; color: var(--nis-navy); font-weight: 800; }
.style-card small { display: block; font-size: 11px; color: var(--nis-muted); margin-top: 2px; line-height: 1.3; }
.style-card .fa-check { margin-left: auto; color: var(--nis-royal); font-size: 12px; opacity: 0; }
.style-card.on { border-color: var(--nis-royal); background: #eef2ff; }
.style-card.on .fa-check { opacity: 1; }

textarea { width: 100%; border: 1.5px solid var(--nis-line); border-radius: 10px; padding: 10px 12px; font: inherit; font-size: 12.5px; color: var(--nis-ink); resize: vertical; min-height: 90px; }
textarea:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }

.seg { display: inline-flex; flex-wrap: wrap; gap: 6px; background: #fafbff; border: 1px solid var(--nis-line-2); border-radius: 999px; padding: 4px; }
.seg-btn { padding: 6px 14px; font-size: 12px; font-weight: 700; border: 0; border-radius: 999px; background: transparent; color: var(--nis-ink-2); cursor: pointer; font-family: inherit; }
.seg-btn.on { background: var(--nis-royal); color: #fff; }
.seg-btn:hover:not(.on) { background: #eef2ff; color: var(--nis-navy); }

.foot { grid-column: span 2; display: flex; justify-content: flex-end; gap: 10px; }
.btn { height: 38px; padding: 0 20px; border-radius: 10px; border: 0; font: inherit; font-weight: 700; font-size: 13px; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; }
.btn.primary { background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; box-shadow: 0 5px 12px rgba(27,47,134,.2); }
.btn.primary:disabled { opacity: .6; cursor: not-allowed; }
.btn.ghost { background: #fff; color: var(--nis-navy); border: 1.5px solid var(--nis-line-2); }

@media (max-width: 760px) { .grid { grid-template-columns: 1fr; } .card, .card.narrow, .foot { grid-column: auto; } }
</style>
