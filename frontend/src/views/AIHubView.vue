<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/lib/api'
import { useAuthStore } from '@/stores/auth'
import { useToast, errMsg } from '@/lib/toast'

const props = defineProps<{ mode?: 'teacher' | 'student' }>()

const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

const data = ref<any>(null)
const loading = ref(true)
const prompt = ref('')
const routing = ref(false)

const isStudent = computed(() => props.mode === 'student'
  || ['parent', 'student'].includes(auth.user?.role || ''))

const firstName = computed(() => {
  const n = auth.user?.full_name || ''
  const parts = n.split(/\s+/).filter(Boolean)
  // Skip honorifics
  for (const p of parts) {
    if (!/^(mr|mrs|ms|miss|dr|rev|pastor|elder|sir|madam|prof)\.?$/i.test(p)) return p
  }
  return parts[0] || ''
})

const greetingLine = computed(() => {
  const h = new Date().getHours()
  const time = h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'
  const who = auth.user?.full_name || firstName.value || ''
  return isStudent.value
    ? `Hi ${firstName.value}! Let's learn something.`
    : `${time}, ${who}.`
})

const subLine = computed(() => isStudent.value
  ? 'Stuck on homework? Pick a tile or ask me a question.'
  : 'What are we working on today? Ask a question, build a lesson note, or pick a quick action below.')

const teacherTiles = [
  { key: 'chat',    icon: 'fa-comments',    title: 'Chat with SIONAI',  sub: 'Open-ended questions, teaching ideas, live school-data lookups.', to: '/ai/chat',            tone: 'chat' },
  { key: 'lesson',  icon: 'fa-feather',     title: 'New lesson note',   sub: 'GES-format plan with subject-aware pedagogy. Single, 3 drafts, or live stream.', to: '/ai/lesson/builder', tone: 'lesson' },
  { key: 'plans',   icon: 'fa-folder-open', title: 'My lesson notes',   sub: 'Every plan you\'ve saved — reprint, rewrite a phase, duplicate.', to: '/ai/plans',           tone: 'plans' },
  { key: 'study',   icon: 'fa-graduation-cap', title: 'Study helpers',  sub: 'Study tips, homework help, BECE & WASSCE past questions.', to: '/ai/chat?topic=study', tone: 'study' },
]

const studentTiles = [
  { key: 'chat',  icon: 'fa-comments',       title: 'Chat',          sub: 'Ask anything — I\'ll explain.',   to: '/ai/chat',             tone: 'chat' },
  { key: 'hw',    icon: 'fa-pen-ruler',      title: 'Homework help', sub: 'Fractions, essays, letters, cells.', to: '/ai/chat?topic=hw',  tone: 'lesson' },
  { key: 'past',  icon: 'fa-circle-question', title: 'Past questions', sub: 'BECE walk-throughs.',             to: '/ai/chat?topic=bece',  tone: 'plans' },
  { key: 'tips',  icon: 'fa-lightbulb',       title: 'Study tips',    sub: 'By subject, for BECE & WASSCE.',   to: '/ai/chat?topic=tips',  tone: 'study' },
]

const tiles = computed(() => isStudent.value ? studentTiles : teacherTiles)

const teacherChips = [
  { label: 'Lesson note for tomorrow',           icon: 'fa-feather' },
  { label: 'How did Class 4 do on the last maths exam?', icon: 'fa-chart-line' },
  { label: 'Who owes fees in my class?',         icon: 'fa-money-bill-wave' },
  { label: 'Explain photosynthesis for KG 2',    icon: 'fa-book' },
  { label: 'BECE 2024 Math Q3',                  icon: 'fa-circle-question' },
]

const studentChips = [
  { label: 'Help me with my fractions homework',   icon: 'fa-pen-ruler' },
  { label: 'Explain photosynthesis simply',        icon: 'fa-book' },
  { label: 'Give me BECE past questions for maths', icon: 'fa-circle-question' },
  { label: 'How do I write an informal letter?',   icon: 'fa-envelope' },
]

const chips = computed(() => isStudent.value ? studentChips : teacherChips)

const helpItems = [
  { k: 'curriculum', icon: 'fa-book',                b: 'GES curriculum',     s: 'Strands & indicators' },
  { k: 'bece',       icon: 'fa-circle-question',     b: 'BECE past papers',   s: 'Walk pupils through them' },
  { k: 'wassce',     icon: 'fa-award',               b: 'WASSCE strategy',    s: 'Subject by subject' },
  { k: 'attend',     icon: 'fa-clipboard-check',     b: 'Take attendance',    s: 'How-to guide' },
  { k: 'fees',       icon: 'fa-file-invoice-dollar', b: 'Fee reminders',      s: 'Send to all parents' },
  { k: 'results',    icon: 'fa-chart-bar',           b: 'Publish results',    s: 'Broadsheet & cards' },
]

onMounted(async () => {
  try {
    const { data: d } = await api.get('/ai/hub/')
    data.value = d
  } catch (e) {
    // Hub endpoint is a nice-to-have; fall back gracefully
    data.value = { conversations: 0, plans: 0, recent_plans: [], provider: null, preferences: null }
  } finally { loading.value = false }
})

async function routePrompt(text?: string) {
  const q = (text ?? prompt.value).trim()
  if (!q || routing.value) return
  routing.value = true
  try {
    const { data: r } = await api.post('/ai/hub/route/', { prompt: q })
    const kind = r?.kind || 'chat'
    if (kind === 'lesson_builder') {
      router.push({ path: '/ai/lesson/builder', query: r.params || {} })
    } else {
      router.push({ path: '/ai/chat', query: { q } })
    }
  } catch (e) {
    router.push({ path: '/ai/chat', query: { q } })
  } finally { routing.value = false }
}

function fmtDate(iso: string) {
  if (!iso) return ''
  const d = new Date(iso)
  const now = new Date()
  const days = Math.floor((now.getTime() - d.getTime()) / 86400000)
  if (days === 0) return 'today'
  if (days === 1) return 'yesterday'
  if (days < 7) return `${days} days ago`
  return d.toLocaleDateString('en-GH', { day: 'numeric', month: 'short' })
}

const stripeClassFor = (subject: string): string => {
  const s = (subject || '').toLowerCase()
  if (s.includes('math')) return 'math'
  if (s.includes('english')) return 'eng'
  if (s.includes('science')) return 'sci'
  if (s.includes('rme') || s.includes('religious')) return 'rme'
  if (s.includes('art')) return 'art'
  if (s.includes('social')) return 'soc'
  return ''
}
</script>

<template>
  <div class="hub">
    <!-- HERO -->
    <section class="hero">
      <div class="hero-row">
        <div class="mascot" :title="isStudent ? 'SIONAI · Study bot' : 'SIONAI'">
          <svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
            <rect x="10" y="20" width="44" height="34" rx="10" fill="#2340b0"/>
            <rect x="16" y="26" width="32" height="18" rx="6" fill="#67e8f9"/>
            <circle cx="24" cy="35" r="2.5" fill="#0f1740"/>
            <circle cx="40" cy="35" r="2.5" fill="#0f1740"/>
            <path d="M24 39 Q 32 43 40 39" stroke="#0f1740" stroke-width="1.5" fill="none"/>
            <line x1="32" y1="14" x2="32" y2="20" stroke="#67e8f9" stroke-width="2"/>
            <circle cx="32" cy="12" r="2.5" fill="#67e8f9"/>
            <text x="32" y="55" font-family="Inter" font-size="6" font-weight="800" fill="#fff" text-anchor="middle">S</text>
          </svg>
        </div>
        <div class="hero-text">
          <div class="hero-eye">SIONAI · {{ isStudent ? 'Your AI study bot' : 'AI assistant for NISDAS' }}</div>
          <h1 class="hero-h1">{{ greetingLine }}</h1>
          <p class="hero-sub">{{ subLine }}</p>
        </div>
        <div class="hero-right" v-if="!isStudent">
          <span v-if="data?.provider?.ready" class="status"><span class="dot"></span>
            {{ data.provider.model || 'SIONAI' }} · ready</span>
          <span v-else class="status off"><span class="dot"></span> Templates only</span>
          <router-link to="/ai/analytics" class="hero-set" title="Lesson notes analytics" style="margin-right:6px">
            <i class="fa-solid fa-chart-column"></i>
          </router-link>
          <router-link to="/ai/preferences" class="hero-set" title="Teacher AI preferences">
            <i class="fa-solid fa-sliders"></i>
          </router-link>
        </div>
      </div>

      <form class="ask" @submit.prevent="routePrompt()">
        <i class="fa-solid fa-sparkles search"></i>
        <input type="text" v-model="prompt"
          :placeholder="isStudent
            ? 'Stuck on homework? Type your question…'
            : 'Ask SIONAI anything, or type a lesson topic — e.g. a lesson note for Class 4 maths fractions'" />
        <button type="submit" class="ask-btn" :disabled="routing || !prompt.trim()">
          <i class="fa-solid fa-paper-plane"></i> {{ routing ? '…' : 'Ask' }}
        </button>
      </form>
      <div class="ask-chips">
        <button v-for="c in chips" :key="c.label" type="button" class="ask-chip" @click="routePrompt(c.label)">
          <i :class="'fa-solid ' + c.icon"></i> {{ c.label }}
        </button>
      </div>
    </section>

    <!-- CONTENT -->
    <div class="content">
      <!-- Action tiles -->
      <div class="tiles">
        <router-link v-for="t in tiles" :key="t.key" :to="t.to" :class="['tile', t.tone]">
          <div class="ic"><i :class="'fa-solid ' + t.icon"></i></div>
          <h3>{{ t.title }}</h3>
          <p>{{ t.sub }}</p>
          <span v-if="t.key === 'chat' && data?.conversations" class="meta"><b>{{ data.conversations }}</b> conversations</span>
          <span v-else-if="t.key === 'plans' && data?.plans" class="meta"><b>{{ data.plans }}</b> saved</span>
          <span v-else-if="t.key === 'lesson' && !isStudent" class="meta">Workflow: <b>outline → expand → review</b></span>
          <i class="fa-solid fa-arrow-right arrow"></i>
        </router-link>
      </div>

      <!-- Recent lesson notes (teacher only) -->
      <div v-if="!isStudent && data?.recent_plans?.length">
        <div class="sect-hd">
          <h2>Recent lesson notes</h2>
          <router-link to="/ai/plans">See all <i class="fa-solid fa-angle-right"></i></router-link>
        </div>
        <div class="recent">
          <router-link v-for="p in data.recent_plans" :key="p.id" :to="`/ai/lesson/${p.id}`" class="rc">
            <div :class="['stripe', stripeClassFor(p.subject)]"></div>
            <h4>{{ p.sub_strand || p.strand || p.subject }}</h4>
            <small>{{ p.subject }} · {{ p.class_name }}<span v-if="p.week"> · W{{ p.week }}</span><span v-if="p.period"> P{{ p.period }}</span></small>
            <div class="foot">
              <span v-if="p.variant_label" class="pill">{{ p.variant_label }}</span>
              <span v-if="p.source === 'llm'" class="pill src"><i class="fa-solid fa-robot"></i> LLM</span>
              <span class="when">{{ fmtDate(p.date || p.created_at) }}</span>
            </div>
          </router-link>
        </div>
      </div>

      <!-- Bottom two-col (teacher only) -->
      <div v-if="!isStudent" class="two-col">
        <section class="panel">
          <h3>Quick help</h3>
          <div class="help-grid">
            <button v-for="h in helpItems" :key="h.k" type="button" class="help" @click="routePrompt(h.b)">
              <div class="hic"><i :class="'fa-solid ' + h.icon"></i></div>
              <div><b>{{ h.b }}</b><small>{{ h.s }}</small></div>
            </button>
          </div>
        </section>

        <section class="panel">
          <h3>Your SIONAI preferences</h3>
          <div class="prefs">
            <router-link to="/ai/preferences" class="row">
              <div><b>Pedagogy</b><small>{{ data?.preferences?.pedagogical_style || 'Not set' }}</small></div>
              <span class="edit">Edit</span>
            </router-link>
            <router-link to="/ai/preferences" class="row">
              <div><b>Default drafts</b><small>{{ data?.preferences?.preferred_variant_count || 1 }} at a time</small></div>
              <span class="edit">Edit</span>
            </router-link>
            <router-link to="/ai/preferences" class="row">
              <div><b>Favourite TLMs</b><small>{{ (data?.preferences?.favourite_tlms || 'Not set').slice(0, 60) }}</small></div>
              <span class="edit">Edit</span>
            </router-link>
            <router-link to="/ai/preferences" class="row">
              <div><b>Default duration</b><small>{{ data?.preferences?.default_duration || '60 min' }}</small></div>
              <span class="edit">Edit</span>
            </router-link>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.hub { display: flex; flex-direction: column; margin: -24px -32px 0; }

/* HERO */
.hero { position: relative; background: linear-gradient(135deg, #1b2f86 0%, #2340b0 50%, #4c6ef5 100%); color: #fff; padding: 28px 36px 32px; overflow: hidden; }
.hero::before { content:''; position:absolute; right:-80px; top:-80px; width:360px; height:360px; background:radial-gradient(circle,rgba(255,255,255,.14),transparent 70%); border-radius:50%; }
.hero::after  { content:''; position:absolute; left:-100px; bottom:-100px; width:300px; height:300px; background:radial-gradient(circle,rgba(0,163,138,.28),transparent 70%); border-radius:50%; }
.hero-row { display:flex; gap:24px; align-items:center; position:relative; z-index:1; }
.mascot { width:88px; height:88px; flex-shrink:0; background:#fff; border-radius:22px; display:grid; place-items:center; box-shadow:0 10px 28px rgba(0,0,0,.2), 0 0 0 6px rgba(255,255,255,.08); }
.mascot svg { width:70%; height:70%; }
.hero-text { flex:1; min-width:0; }
.hero-eye { font-size:11px; font-weight:800; letter-spacing:1.5px; text-transform:uppercase; opacity:.75; }
.hero-h1 { font-size:26px; font-weight:800; margin:4px 0 2px; letter-spacing:-0.5px; }
.hero-sub { font-size:13px; opacity:.85; margin:0; }
.hero-right { display:flex; flex-direction:column; align-items:flex-end; gap:10px; }
.status { display:inline-flex; align-items:center; gap:6px; background:rgba(16,185,129,.22); color:#dcfce7; padding:4px 10px; border-radius:999px; font-size:10.5px; font-weight:700; }
.status.off { background:rgba(255,255,255,.14); color:#fff; }
.status .dot { width:6px; height:6px; border-radius:50%; background:#10b981; }
.status.off .dot { background:#fcd34d; }
.hero-set { background:rgba(255,255,255,.1); border:1px solid rgba(255,255,255,.18); color:#fff; width:34px; height:34px; border-radius:10px; display:grid; place-items:center; font-size:13px; text-decoration:none; }
.hero-set:hover { background:rgba(255,255,255,.2); }

.ask { margin-top:22px; background:#fff; border-radius:14px; padding:6px 6px 6px 18px; display:flex; align-items:center; gap:10px; box-shadow:0 10px 30px rgba(0,0,0,.18); position:relative; z-index:1; }
.ask .search { color:#64748b; font-size:14px; }
.ask input { flex:1; border:0; outline:0; font:inherit; font-size:14px; color:var(--nis-ink); background:transparent; height:42px; }
.ask input::placeholder { color:var(--nis-muted); }
.ask-btn { height:40px; padding:0 18px; background:linear-gradient(135deg,#1d7a46,#0e7a44); color:#fff; border:0; border-radius:10px; font:inherit; font-weight:700; font-size:13px; cursor:pointer; display:inline-flex; align-items:center; gap:7px; }
.ask-btn:disabled { opacity:.5; cursor:not-allowed; }
.ask-chips { margin-top:10px; display:flex; gap:6px; flex-wrap:wrap; position:relative; z-index:1; }
.ask-chip { background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.22); color:#fff; padding:4px 10px; border-radius:999px; font:inherit; font-size:11px; font-weight:600; cursor:pointer; display:inline-flex; align-items:center; gap:5px; }
.ask-chip:hover { background:rgba(255,255,255,.22); }
.ask-chip i { font-size:9px; opacity:.8; }

/* content */
.content { padding:22px 36px 32px; display:flex; flex-direction:column; gap:22px; }

.tiles { display:grid; grid-template-columns:repeat(4,1fr); gap:14px; }
.tile { background:#fff; border:1px solid var(--nis-line); border-radius:14px; padding:16px 18px; cursor:pointer; display:flex; flex-direction:column; gap:6px; text-decoration:none; color:inherit; transition:transform .15s, box-shadow .15s; position:relative; overflow:hidden; }
.tile:hover { transform:translateY(-3px); box-shadow:0 14px 28px rgba(15,23,42,.1); }
.tile .ic { width:44px; height:44px; border-radius:12px; display:grid; place-items:center; font-size:18px; margin-bottom:4px; }
.tile.chat   .ic { background:#eef2ff;        color:#2340b0; }
.tile.lesson .ic { background:#e8f5ee;        color:#0e7a44; }
.tile.plans  .ic { background:#fff4e0;        color:#b26a00; }
.tile.study  .ic { background:#efe7ff;        color:#6b21a8; }
.tile h3 { font-size:14px; font-weight:800; color:var(--nis-navy); margin:0; letter-spacing:-0.2px; }
.tile p  { font-size:11.5px; color:var(--nis-muted); margin:0; line-height:1.4; }
.tile .meta { margin-top:4px; font-size:10.5px; color:var(--nis-muted); font-weight:700; }
.tile .meta b { color:var(--nis-navy); }
.tile .arrow { position:absolute; right:16px; bottom:16px; color:var(--nis-muted); font-size:11px; opacity:0; transition:opacity .15s; }
.tile:hover .arrow { opacity:1; color:#2340b0; }

.sect-hd { display:flex; align-items:center; justify-content:space-between; margin-bottom:8px; }
.sect-hd h2 { font-size:12px; font-weight:800; letter-spacing:.8px; text-transform:uppercase; color:var(--nis-muted); margin:0; }
.sect-hd a { font-size:12px; font-weight:700; color:#2340b0; text-decoration:none; }
.sect-hd a:hover { text-decoration:underline; }

.recent { display:grid; grid-template-columns:repeat(auto-fill, minmax(190px, 1fr)); gap:12px; }
.rc { background:#fff; border:1px solid var(--nis-line); border-radius:12px; padding:12px; cursor:pointer; display:flex; flex-direction:column; gap:6px; text-decoration:none; color:inherit; transition:transform .15s, box-shadow .15s; }
.rc:hover { transform:translateY(-2px); box-shadow:0 10px 20px rgba(15,23,42,.08); }
.rc .stripe { height:3px; border-radius:999px; background:#2340b0; width:40%; }
.rc .stripe.math { background:#0e7a7a; } .rc .stripe.eng { background:#2340b0; } .rc .stripe.sci { background:#0e7a44; } .rc .stripe.rme { background:#6b21a8; } .rc .stripe.art { background:#b26a00; } .rc .stripe.soc { background:#c2410c; }
.rc h4 { font-size:12px; font-weight:800; color:var(--nis-navy); margin:0; letter-spacing:-0.2px; line-height:1.25; }
.rc small { font-size:10.5px; color:var(--nis-muted); }
.rc .foot { font-size:10px; color:var(--nis-muted); font-weight:600; margin-top:4px; display:flex; align-items:center; gap:4px; }
.rc .foot .pill { background:#eef2ff; color:#2340b0; padding:2px 6px; border-radius:999px; font-weight:800; font-size:9px; }
.rc .foot .pill.src { background:#e8f5ee; color:#0e7a44; }
.rc .foot .pill.src i { font-size:7px; margin-right:3px; }
.rc .foot .when { margin-left:auto; }

.two-col { display:grid; grid-template-columns:2fr 1fr; gap:16px; }
.panel { background:#fff; border:1px solid var(--nis-line); border-radius:12px; padding:14px 16px; }
.panel h3 { font-size:12.5px; font-weight:800; color:var(--nis-navy); margin:0 0 10px; }
.help-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(180px, 1fr)); gap:8px; }
.help { background:#fafbff; border:1px solid var(--nis-line); border-radius:10px; padding:10px 12px; cursor:pointer; display:flex; align-items:center; gap:10px; text-align:left; font:inherit; color:inherit; }
.help:hover { border-color:#2340b0; background:#fff; }
.help .hic { width:28px; height:28px; border-radius:8px; display:grid; place-items:center; font-size:11px; background:#dbf6f1; color:#0e7a7a; flex-shrink:0; }
.help b { display:block; font-size:11.5px; color:var(--nis-navy); line-height:1.2; }
.help small { font-size:10px; color:var(--nis-muted); }

.prefs { display:flex; flex-direction:column; gap:6px; }
.prefs .row { display:flex; justify-content:space-between; align-items:center; padding:8px 10px; background:#fafbff; border-radius:8px; font-size:11.5px; text-decoration:none; color:inherit; }
.prefs .row:hover { background:#f1f5f9; }
.prefs .row b { color:var(--nis-navy); font-weight:700; display:block; }
.prefs .row small { color:var(--nis-muted); display:block; margin-top:1px; }
.prefs .edit { color:#2340b0; font-size:11px; font-weight:700; }

@media (max-width:980px) {
  .tiles { grid-template-columns:repeat(2,1fr); }
  .two-col { grid-template-columns:1fr; }
  .hero { padding:22px 20px 24px; }
  .content { padding:18px 20px 24px; }
  .hub { margin:-24px -20px 0; }
}
</style>
