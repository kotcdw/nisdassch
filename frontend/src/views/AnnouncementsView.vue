<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AlertSignupModal from '@/components/public/AlertSignupModal.vue'
import { api } from '@/lib/api'

interface Row {
  id: number; title: string; slug: string; summary: string
  category: string; category_display: string; category_colour: string
  is_pinned: boolean; published_at: string; author_name?: string | null
}
interface Cat { key: string; label: string; colour: string; count: number }

const route = useRoute()
const router = useRouter()

const q = ref('')
const activeCat = ref('')
const page = ref(1)
const rows = ref<Row[]>([])
const categories = ref<Cat[]>([])
const total = ref(0)
const hasNext = ref(false)
const loading = ref(false)
const err = ref('')
const alertsOpen = ref(false)

// Hydrate state from URL
onMounted(() => {
  q.value = String(route.query.q || '')
  activeCat.value = String(route.query.category || '')
  page.value = Math.max(1, Number(route.query.page || 1))
  load()
})

async function load() {
  loading.value = true; err.value = ''
  try {
    const { data } = await api.get('/public/announcements/', {
      params: {
        ...(q.value ? { q: q.value } : {}),
        ...(activeCat.value ? { category: activeCat.value } : {}),
        page: page.value,
        page_size: 12,
      },
    })
    rows.value = data.results || []
    categories.value = data.categories || []
    total.value = data.total || 0
    hasNext.value = !!data.has_next
    router.replace({ query: {
      ...(q.value ? { q: q.value } : {}),
      ...(activeCat.value ? { category: activeCat.value } : {}),
      ...(page.value > 1 ? { page: String(page.value) } : {}),
    } })
  } catch (e: any) {
    err.value = e?.response?.data?.detail || "We couldn't load announcements right now."
  } finally { loading.value = false }
}

// Debounced search
let searchTimer: number | undefined
watch(q, () => {
  window.clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => { page.value = 1; load() }, 250)
})
watch(activeCat, () => { page.value = 1; load() })

function goPrev() { if (page.value > 1) { page.value--; load(); window.scrollTo({ top: 0, behavior: 'smooth' }) } }
function goNext() { if (hasNext.value) { page.value++; load(); window.scrollTo({ top: 0, behavior: 'smooth' }) } }

const empty = computed(() => !loading.value && !rows.value.length)

function fmtDate(iso: string) {
  if (!iso) return ''
  const d = new Date(iso)
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })
}
function relative(iso: string) {
  if (!iso) return ''
  const diff = (Date.now() - new Date(iso).getTime()) / 1000
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`
  if (diff < 2592000) return `${Math.floor(diff / 86400)}d ago`
  return fmtDate(iso)
}
</script>

<template>
  <div class="board-page">
    <!-- Hero -->
    <header class="board-hero">
      <div class="hero-inner">
        <div class="brand-row">
          <div class="badge"><i class="fa-regular fa-newspaper"></i></div>
          <div>
            <small>Notice board · News & announcements</small>
            <h1>School announcements</h1>
          </div>
        </div>
        <nav class="hero-nav">
          <button type="button" class="alert-cta" @click="alertsOpen = true"><i class="fa-solid fa-bell"></i> Get SMS alerts</button>
          <RouterLink to="/">Home</RouterLink>
          <RouterLink to="/apply">Apply</RouterLink>
          <RouterLink to="/signin">Sign in</RouterLink>
        </nav>
      </div>
      <div class="search-bar">
        <i class="fa-solid fa-magnifying-glass"></i>
        <input v-model="q" type="search" placeholder="Search announcements — fees, terms, events, PTA" aria-label="Search announcements" />
      </div>
    </header>

    <!-- Category chips -->
    <div class="chip-strip">
      <div class="chip-inner">
        <button type="button" class="chip" :class="{ on: !activeCat }" @click="activeCat = ''">
          All <span class="count">{{ total }}</span>
        </button>
        <button v-for="c in categories" :key="c.key" type="button" class="chip" :class="{ on: activeCat === c.key }" @click="activeCat = activeCat === c.key ? '' : c.key">
          <span class="dot" :style="{ background: c.colour }"></span>
          {{ c.label }} <span class="count">{{ c.count }}</span>
        </button>
      </div>
    </div>

    <!-- Body -->
    <main class="board-body">
      <!-- Loading -->
      <div v-if="loading && !rows.length" class="loading">
        <i class="fa-solid fa-circle-notch fa-spin"></i> Loading announcements…
      </div>

      <!-- Error -->
      <div v-else-if="err" class="err">
        <i class="fa-solid fa-circle-exclamation"></i> {{ err }}
      </div>

      <!-- Empty -->
      <div v-else-if="empty" class="empty">
        <i class="fa-regular fa-folder-open"></i>
        <p v-if="q || activeCat">No announcements match this filter.</p>
        <p v-else>Nothing on the notice board right now.</p>
        <button v-if="q || activeCat" type="button" class="link-btn" @click="q = ''; activeCat = ''">Clear filters</button>
      </div>

      <!-- Grid -->
      <div v-else class="grid">
        <RouterLink v-for="a in rows" :key="a.id"
          :to="{ name: 'announcement_detail', params: { id: a.id } }"
          class="card" :class="{ pinned: a.is_pinned }">
          <header class="card-head">
            <span class="cat" :style="{ '--cat': a.category_colour } as any"><i class="fa-solid fa-circle-dot"></i> {{ a.category_display }}</span>
            <span v-if="a.is_pinned" class="pin" title="Pinned"><i class="fa-solid fa-thumbtack"></i></span>
          </header>
          <h3>{{ a.title }}</h3>
          <p>{{ a.summary || '' }}</p>
          <footer class="card-foot">
            <small><i class="fa-regular fa-clock"></i> {{ relative(a.published_at) }}</small>
            <span class="read-more">Read more <i class="fa-solid fa-arrow-right"></i></span>
          </footer>
        </RouterLink>
      </div>

      <!-- Pagination -->
      <div v-if="!empty && (page > 1 || hasNext)" class="pager">
        <button type="button" class="pg-btn" :disabled="page === 1 || loading" @click="goPrev">
          <i class="fa-solid fa-arrow-left"></i> Previous
        </button>
        <span class="pg-info">Page {{ page }}</span>
        <button type="button" class="pg-btn" :disabled="!hasNext || loading" @click="goNext">
          Next <i class="fa-solid fa-arrow-right"></i>
        </button>
      </div>
    </main>

    <AlertSignupModal :open="alertsOpen" @close="alertsOpen = false" />

    <footer class="board-foot">
      © {{ new Date().getFullYear() }} Naylor International S.D.A School ·
      <RouterLink to="/privacy">Privacy</RouterLink> ·
      <RouterLink to="/terms">Terms</RouterLink>
    </footer>
  </div>
</template>

<style scoped>
.board-page { min-height: 100vh; background: #f6f8fc; color: var(--nis-ink); }

/* Hero */
.board-hero {
  background:
    linear-gradient(135deg, rgba(15,23,64,0.92) 0%, rgba(27,47,134,0.86) 55%, rgba(35,64,176,0.80) 100%),
    url('/img/school.jpg') center/cover no-repeat;
  color: #fff;
}
.hero-inner { max-width: 1120px; margin: 0 auto; padding: 44px 32px 28px; display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; flex-wrap: wrap; }
.brand-row { display: flex; align-items: flex-start; gap: 16px; }
.badge { width: 54px; height: 54px; border-radius: 15px; background: #fff; color: #1b2f86; display: grid; place-items: center; font-size: 22px; box-shadow: 0 12px 26px rgba(0,0,0,.25); flex-shrink: 0; }
.brand-row small { font-size: 11px; font-weight: 800; letter-spacing: 1.5px; text-transform: uppercase; color: #79f3cf; display: block; margin-bottom: 8px; }
.brand-row h1 { font-size: 30px; font-weight: 800; margin: 0; letter-spacing: -0.5px; line-height: 1.15; }
.hero-nav { display: flex; gap: 6px; }
.hero-nav a { font-size: 12.5px; color: #fff; text-decoration: none; font-weight: 700; padding: 8px 14px; border-radius: 8px; border: 1px solid rgba(255,255,255,.22); transition: background .15s; }
.hero-nav a:hover { background: rgba(255,255,255,.14); }

.search-bar { max-width: 1120px; margin: 0 auto; padding: 0 32px 24px; position: relative; }
.search-bar i { position: absolute; left: 48px; top: 50%; transform: translateY(-50%); color: rgba(255,255,255,.7); font-size: 14px; }
.search-bar input { width: 100%; height: 48px; padding: 0 16px 0 46px; border: 0; border-radius: 12px; background: rgba(255,255,255,.14); color: #fff; font: inherit; font-size: 14px; backdrop-filter: blur(6px); box-shadow: inset 0 0 0 1px rgba(255,255,255,.18); transition: background .15s, box-shadow .15s; }
.search-bar input::placeholder { color: rgba(255,255,255,.6); }
.search-bar input:focus { outline: none; background: rgba(255,255,255,.2); box-shadow: inset 0 0 0 1px rgba(255,255,255,.4); }

/* Chip strip */
.chip-strip { background: #fff; border-bottom: 1px solid var(--nis-line); overflow-x: auto; -webkit-overflow-scrolling: touch; }
.chip-inner { max-width: 1120px; margin: 0 auto; padding: 14px 32px; display: flex; gap: 8px; align-items: center; flex-wrap: nowrap; white-space: nowrap; }
.chip { background: #fff; border: 1.5px solid var(--nis-line-2); border-radius: 999px; padding: 7px 14px; font: inherit; font-size: 12.5px; font-weight: 700; color: var(--nis-ink-2); cursor: pointer; display: inline-flex; align-items: center; gap: 8px; transition: all .15s; flex-shrink: 0; }
.chip:hover { border-color: var(--nis-royal); color: var(--nis-royal); }
.chip.on { background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; border-color: #1b2f86; }
.chip .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.chip .count { font-size: 11px; font-weight: 700; padding: 1px 7px; border-radius: 999px; background: rgba(0,0,0,.08); }
.chip.on .count { background: rgba(255,255,255,.22); }

/* Body */
.board-body { max-width: 1120px; margin: 0 auto; padding: 32px; }
.loading, .empty, .err { padding: 60px 20px; text-align: center; color: var(--nis-muted); font-size: 14px; }
.loading i, .empty i, .err i { font-size: 32px; opacity: .6; display: block; margin-bottom: 10px; }
.err { color: #c62828; }
.empty p { font-size: 15px; color: var(--nis-ink-2); font-weight: 600; margin: 0 0 8px; }
.link-btn { background: transparent; border: 0; font: inherit; font-size: 12.5px; color: var(--nis-royal); font-weight: 700; cursor: pointer; }
.link-btn:hover { text-decoration: underline; }

/* Grid */
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 16px; }
.card { background: #fff; border: 1px solid var(--nis-line); border-radius: 14px; padding: 20px 22px 18px; display: flex; flex-direction: column; gap: 10px; text-decoration: none; color: inherit; transition: border-color .15s, box-shadow .15s, transform .08s; position: relative; overflow: hidden; }
.card::before { content: ''; position: absolute; top: 0; left: 0; right: 0; height: 3px; background: var(--cat, #2340b0); }
.card:hover { border-color: var(--nis-royal); box-shadow: 0 10px 24px rgba(15,23,42,.08); transform: translateY(-1px); }
.card.pinned { background: linear-gradient(180deg, #fffaf0 0%, #fff 60%); }
.card-head { display: flex; justify-content: space-between; align-items: center; }
.cat { display: inline-flex; align-items: center; gap: 6px; font-size: 10.5px; font-weight: 800; color: var(--cat, #2340b0); letter-spacing: .6px; text-transform: uppercase; }
.cat i { font-size: 7px; }
.pin { color: #f59e0b; font-size: 12px; }
.card h3 { font-size: 16px; font-weight: 800; color: var(--nis-navy); margin: 0; letter-spacing: -0.3px; line-height: 1.3; }
.card p { font-size: 13px; color: var(--nis-ink-2); line-height: 1.55; margin: 0; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.card-foot { margin-top: auto; display: flex; justify-content: space-between; align-items: center; padding-top: 10px; border-top: 1px dashed var(--nis-line); }
.card-foot small { font-size: 11px; color: var(--nis-muted); font-weight: 600; display: inline-flex; align-items: center; gap: 4px; }
.card-foot .read-more { font-size: 11.5px; font-weight: 800; color: var(--nis-royal); display: inline-flex; align-items: center; gap: 4px; transition: gap .15s; }
.card:hover .read-more { gap: 8px; }

/* Pager */
.pager { display: flex; justify-content: center; align-items: center; gap: 12px; margin-top: 32px; }
.pg-btn { height: 40px; padding: 0 16px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; background: #fff; font: inherit; font-size: 13px; font-weight: 700; color: var(--nis-ink-2); cursor: pointer; display: inline-flex; align-items: center; gap: 8px; transition: border-color .15s, color .15s; }
.pg-btn:hover:not(:disabled) { border-color: var(--nis-royal); color: var(--nis-royal); }
.pg-btn:disabled { opacity: .5; cursor: not-allowed; }
.pg-info { font-size: 12.5px; font-weight: 700; color: var(--nis-muted); }

.board-foot { text-align: center; font-size: 12px; color: var(--nis-muted); padding: 24px 0 40px; }
.board-foot a { color: var(--nis-muted); text-decoration: none; }
.board-foot a:hover { color: var(--nis-navy); }

@media (max-width: 640px) {
  .hero-inner { padding: 28px 20px 16px; }
  .brand-row h1 { font-size: 22px; }
  .search-bar { padding: 0 20px 20px; }
  .chip-inner { padding: 12px 20px; }
  .board-body { padding: 24px 20px 32px; }
  .grid { grid-template-columns: 1fr; }
}

.alert-cta { font-size: 12.5px; color: #1b2f86; background: #fff; text-decoration: none; font-weight: 800; padding: 8px 14px; border-radius: 8px; border: 0; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; box-shadow: 0 6px 14px rgba(0,0,0,.18); transition: transform .08s, box-shadow .15s; }
.alert-cta:hover { box-shadow: 0 10px 20px rgba(0,0,0,.22); }
.alert-cta:active { transform: translateY(1px); }
</style>
