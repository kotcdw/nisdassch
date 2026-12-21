<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { api } from '@/lib/api'

interface Detail {
  id: number; title: string; slug: string; summary: string; body: string
  category: string; category_display: string; category_colour: string
  is_pinned: boolean; published_at: string
  cover_image?: string | null; author_name?: string | null
}

const route = useRoute()
const data = ref<Detail | null>(null)
const loading = ref(true)
const err = ref('')

async function load() {
  loading.value = true; err.value = ''
  try {
    const { data: d } = await api.get(`/public/announcements/${route.params.id}/`)
    data.value = d
  } catch (e: any) {
    err.value = e?.response?.status === 404
      ? 'This announcement is no longer available.'
      : "We couldn't load this announcement right now."
    data.value = null
  } finally { loading.value = false }
}
onMounted(load)
watch(() => route.params.id, load)

function fmt(iso: string) {
  if (!iso) return ''
  return new Date(iso).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
}
</script>

<template>
  <div class="detail-page">
    <header class="detail-hero">
      <div class="hero-inner">
        <div class="brand-row">
          <div class="badge"><i class="fa-regular fa-newspaper"></i></div>
          <div>
            <small>Notice board</small>
            <h1>School announcement</h1>
          </div>
        </div>
        <nav class="hero-nav">
          <RouterLink to="/announcements">All announcements</RouterLink>
          <RouterLink to="/">Home</RouterLink>
        </nav>
      </div>
    </header>

    <main class="detail-body">
      <RouterLink to="/announcements" class="back-link"><i class="fa-solid fa-arrow-left"></i> Back to the notice board</RouterLink>

      <div v-if="loading" class="loading">
        <i class="fa-solid fa-circle-notch fa-spin"></i> Loading…
      </div>

      <div v-else-if="err" class="err">
        <i class="fa-solid fa-circle-exclamation"></i>
        <p>{{ err }}</p>
        <RouterLink to="/announcements" class="back-btn">See all announcements</RouterLink>
      </div>

      <article v-else-if="data" class="article">
        <div class="article-meta">
          <span class="cat" :style="{ '--cat': data.category_colour } as any">
            <i class="fa-solid fa-circle-dot"></i> {{ data.category_display }}
          </span>
          <span v-if="data.is_pinned" class="pin"><i class="fa-solid fa-thumbtack"></i> Pinned</span>
          <time>{{ fmt(data.published_at) }}</time>
        </div>

        <h1 class="article-title">{{ data.title }}</h1>

        <p v-if="data.summary" class="article-lead">{{ data.summary }}</p>

        <img v-if="data.cover_image" :src="data.cover_image" :alt="data.title" class="article-cover" />

        <div class="article-body">{{ data.body }}</div>

        <footer class="article-foot">
          <small v-if="data.author_name">Posted by {{ data.author_name }}</small>
          <RouterLink to="/announcements" class="more-link">More from the notice board <i class="fa-solid fa-arrow-right"></i></RouterLink>
        </footer>
      </article>
    </main>

    <footer class="detail-foot">
      © {{ new Date().getFullYear() }} Naylor International S.D.A School ·
      <RouterLink to="/privacy">Privacy</RouterLink> ·
      <RouterLink to="/terms">Terms</RouterLink>
    </footer>
  </div>
</template>

<style scoped>
.detail-page { min-height: 100vh; background: #f6f8fc; color: var(--nis-ink); }

.detail-hero {
  background:
    linear-gradient(135deg, rgba(15,23,64,0.92) 0%, rgba(27,47,134,0.86) 55%, rgba(35,64,176,0.80) 100%),
    url('/img/school.jpg') center/cover no-repeat;
  color: #fff;
}
.hero-inner { max-width: 820px; margin: 0 auto; padding: 44px 32px; display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; flex-wrap: wrap; }
.brand-row { display: flex; align-items: flex-start; gap: 16px; }
.badge { width: 50px; height: 50px; border-radius: 15px; background: #fff; color: #1b2f86; display: grid; place-items: center; font-size: 20px; box-shadow: 0 10px 22px rgba(0,0,0,.25); flex-shrink: 0; }
.brand-row small { font-size: 11px; font-weight: 800; letter-spacing: 1.5px; text-transform: uppercase; color: #79f3cf; display: block; margin-bottom: 6px; }
.brand-row h1 { font-size: 24px; font-weight: 800; margin: 0; letter-spacing: -0.4px; }
.hero-nav { display: flex; gap: 6px; }
.hero-nav a { font-size: 12.5px; color: #fff; text-decoration: none; font-weight: 700; padding: 8px 14px; border-radius: 8px; border: 1px solid rgba(255,255,255,.22); }
.hero-nav a:hover { background: rgba(255,255,255,.14); }

.detail-body { max-width: 820px; margin: 0 auto; padding: 24px 32px 48px; }
.back-link { display: inline-flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 700; color: var(--nis-muted); text-decoration: none; padding: 8px 0 16px; }
.back-link:hover { color: var(--nis-royal); }

.loading, .err { background: #fff; border: 1px solid var(--nis-line); border-radius: 14px; padding: 60px 24px; text-align: center; color: var(--nis-muted); }
.loading i, .err i { font-size: 32px; opacity: .6; display: block; margin-bottom: 12px; }
.err p { font-size: 14px; color: var(--nis-ink-2); margin: 0 0 16px; font-weight: 600; }
.back-btn { display: inline-flex; align-items: center; height: 40px; padding: 0 20px; border-radius: 10px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; font-weight: 700; font-size: 13.5px; text-decoration: none; box-shadow: 0 8px 20px rgba(27,47,134,.25); }

.article { background: #fff; border: 1px solid var(--nis-line); border-radius: 16px; padding: 36px 44px; box-shadow: 0 2px 10px rgba(15,23,42,.04); }
.article-meta { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; font-size: 12px; color: var(--nis-muted); margin-bottom: 16px; }
.cat { display: inline-flex; align-items: center; gap: 6px; font-size: 11px; font-weight: 800; color: var(--cat, #2340b0); letter-spacing: .6px; text-transform: uppercase; }
.cat i { font-size: 7px; }
.pin { display: inline-flex; align-items: center; gap: 4px; color: #f59e0b; font-weight: 800; font-size: 11px; letter-spacing: .3px; text-transform: uppercase; }
.article-meta time { font-size: 12.5px; }
.article-title { font-size: 32px; font-weight: 800; color: var(--nis-navy); margin: 0 0 16px; line-height: 1.2; letter-spacing: -0.6px; }
.article-lead { font-size: 16px; color: var(--nis-ink-2); font-weight: 500; line-height: 1.55; margin: 0 0 24px; padding-bottom: 20px; border-bottom: 1px solid var(--nis-line); }
.article-cover { width: 100%; height: auto; max-height: 420px; object-fit: cover; border-radius: 12px; margin: 0 0 24px; }
.article-body { font-size: 15.5px; line-height: 1.8; color: var(--nis-ink); white-space: pre-wrap; margin-bottom: 24px; }

.article-foot { padding-top: 20px; border-top: 1px solid var(--nis-line); display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }
.article-foot small { font-size: 12.5px; color: var(--nis-muted); font-weight: 600; }
.more-link { font-size: 13px; font-weight: 700; color: var(--nis-royal); text-decoration: none; display: inline-flex; align-items: center; gap: 6px; transition: gap .15s; }
.more-link:hover { gap: 10px; }

.detail-foot { text-align: center; font-size: 12px; color: var(--nis-muted); padding: 24px 0 40px; }
.detail-foot a { color: var(--nis-muted); text-decoration: none; }

@media (max-width: 640px) {
  .hero-inner { padding: 28px 20px; }
  .brand-row h1 { font-size: 20px; }
  .detail-body { padding: 20px 20px 32px; }
  .article { padding: 24px 24px; border-radius: 14px; }
  .article-title { font-size: 24px; }
  .article-lead { font-size: 14.5px; }
  .article-body { font-size: 14.5px; line-height: 1.7; }
}
</style>
