<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter, useRoute, RouterLink } from 'vue-router'
import ApplyView from '@/views/ApplyView.vue'
import SignInView from '@/views/SignInView.vue'
import AlertSignupModal from '@/components/public/AlertSignupModal.vue'
import { useAuthStore } from '@/stores/auth'
import { api } from '@/lib/api'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const menuOpen = ref(false)
const applyOpen = ref(false)
const signinOpen = ref(false)
function openApply() { applyOpen.value = true; signinOpen.value = false; menuOpen.value = false }
function closeApply() { applyOpen.value = false }
function toggleApply() { if (!applyOpen.value) signinOpen.value = false; applyOpen.value = !applyOpen.value; menuOpen.value = false }
function toggleSignin() { if (!signinOpen.value) applyOpen.value = false; signinOpen.value = !signinOpen.value; menuOpen.value = false }
function closeSignin() { signinOpen.value = false }
// Escape key does NOT close the Admission drawer — user must click the × to close (data is persisted)
const alertsOpen = ref(false)

interface Announcement { id: number; title: string; summary: string; body: string; published_at: string; category: string; category_display: string; is_pinned: boolean }
const announcements = ref<Announcement[]>([])
const school = ref<{ name: string; motto: string; phone: string; email: string; address: string } | null>(null)
const term = ref<{ name: string; year: string } | null>(null)

onMounted(async () => {
  if (route.query.signin === '1' && !auth.isAuthenticated) {
    const next = typeof route.query.next === 'string' ? route.query.next : ''
    router.replace({ name: 'signin', query: next ? { next } : {} })
    return
  }
  try {
    const { data } = await api.get('/public/site/')
    announcements.value = data.announcements
    school.value = data.school
    term.value = data.term
  } catch {}
})

function signInClick() {
  if (auth.isAuthenticated) { router.push('/dashboard'); return }
  toggleSignin()
}

const steps = [
  { n: 1, title: 'Apply online',   body: "Fill in the admission form with your child's and guardian's details." },
  { n: 2, title: 'We review',      body: 'The school reviews your application and may invite you for a short screening.' },
  { n: 3, title: 'Offer & enrol',  body: 'Accept your place, complete enrolment and get ready to start.' },
]
</script>

<template>
  <div class="min-h-screen font-serif text-ink bg-bodybg" style="font-size:17px">

    <!-- NAV -->
    <header class="nis-nav">
      <div class="nis-nav-inner">
        <!-- Left: brand -->
        <a href="#home" class="nis-brand">
          <img src="/img/app-logo.png" alt="NISDAS" />
          <span>NISDAS</span>
        </a>

        <!-- Right: links · divider · actions -->
        <div class="nis-right">
          <nav class="nis-links" aria-label="Primary">
            <a href="#home">Home</a>
            <a href="#announcements">Announcements</a>
            <a href="#about">About</a>
            <a href="#programs">Programs</a>
            <a href="#admissions">Admissions</a>
          </nav>
          <span class="nis-divider" aria-hidden="true"></span>
          <div class="nis-actions">
            <button class="nis-btn nis-btn-outline" @click="signInClick">{{ auth.isAuthenticated ? 'Open app' : 'Sign in' }}</button>
            <button class="nis-btn nis-btn-white" @click="toggleApply">Apply</button>
            <button class="nis-burger" :aria-expanded="menuOpen" aria-label="Menu" @click="menuOpen = !menuOpen">
              <svg v-if="!menuOpen" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg>
              <svg v-else viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
            </button>
          </div>
        </div>
      </div>

      <!-- Mobile menu -->
      <Transition name="menu">
        <div v-if="menuOpen" class="nis-mobile">
          <a href="#home" @click="menuOpen = false">Home</a>
          <a href="#announcements" @click="menuOpen = false">Announcements</a>
          <a href="#about" @click="menuOpen = false">About</a>
          <a href="#programs" @click="menuOpen = false">Programs</a>
          <a href="#admissions" @click="menuOpen = false">Admissions</a>
          <div class="nis-mobile-actions">
            <button class="nis-btn nis-btn-outline" @click="menuOpen = false; signInClick()">{{ auth.isAuthenticated ? 'Open app' : 'Sign in' }}</button>
            <button class="nis-btn nis-btn-green" @click="openApply">Apply for admission</button>
          </div>
        </div>
      </Transition>
    </header>

    <!-- HERO — school.jpg background with exact nisdas.com overlay -->
    <section id="home" class="relative overflow-hidden"
      style="background: url('/img/school.jpg') center/cover no-repeat; min-height:660px">
      <!-- hp-hero-shade: exact vertical gradient from nisdas.com -->
      <div class="absolute inset-0"
        style="background: linear-gradient(rgba(8,12,38,0.6) 0%, rgba(8,12,38,0.66) 50%, rgba(8,12,38,0.85) 100%)"></div>
      <!-- hp-hero-inner: centered brand, Apply + Sign in CTAs -->
      <div class="relative min-h-[660px] grid place-items-center px-6">
        <div class="relative">
          <div class="absolute pointer-events-none"
            style="inset:-45% -28%; background: radial-gradient(rgba(8,12,38,0.7) 0%, rgba(8,12,38,0.32) 48%, transparent 72%); filter: blur(12px); z-index:-1"></div>
          <h1 class="text-white text-center relative z-10"
            style="font-size:clamp(3rem,8vw,5.78rem); letter-spacing:-1.156px; font-weight:800; text-shadow: rgba(0,0,0,.85) 0 2px 6px, rgba(0,0,0,.65) 0 0 48px">NISDAS</h1>
          <p class="nis-hero-sub relative z-10">Naylor International S.D.A School · Learning, growing and playing together</p>
          <div class="nis-hero-cta relative z-10">
            <button class="nis-btn nis-btn-green nis-btn-lg" @click="openApply">Apply for admission</button>
            <button class="nis-btn nis-btn-outline nis-btn-lg" @click="signInClick">{{ auth.isAuthenticated ? 'Open the app' : 'Parent / staff sign in' }}</button>
          </div>
        </div>
      </div>
    </section>

    <!-- ANNOUNCEMENTS — white bg, live from /public/announcements/ -->
    <section id="announcements" class="bg-white" style="padding:72px 24px">
      <div class="max-w-[1080px] mx-auto">
        <div class="flex justify-between items-end gap-4 flex-wrap mb-5">
          <div>
            <span class="nis-eyebrow" style="font-size:13.6px; letter-spacing:1.632px">Announcements</span>
            <h2 class="nis-h2 mt-3" style="font-size:35.84px; letter-spacing:-0.717px; margin-bottom:0">Notices &amp; news from the school</h2>
          </div>
          <div class="ann-cta-row">
            <button type="button" class="alert-cta-home" @click="alertsOpen = true"><i class="fa-solid fa-bell"></i> Get SMS alerts</button>
            <RouterLink to="/announcements" class="see-all">
              See all <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>
            </RouterLink>
          </div>
        </div>

        <p v-if="!announcements.length" style="color:#5b6478; font-size:17px">No announcements at the moment — please check back soon.</p>

        <div v-else class="grid md:grid-cols-3 gap-6 mt-2">
          <RouterLink v-for="a in announcements.slice(0, 6)" :key="a.id"
            :to="{ name: 'announcement_detail', params: { id: a.id } }"
            class="ann-card">
            <div class="ann-head">
              <span class="ann-cat" :style="{ '--cat': (a as any).category_colour || '#2340b0' } as any">
                <i class="fa-solid fa-circle-dot"></i> {{ a.category_display }}
              </span>
              <span v-if="a.is_pinned" class="ann-pin"><i class="fa-solid fa-thumbtack"></i></span>
            </div>
            <h3>{{ a.title }}</h3>
            <p>{{ a.summary || a.body?.slice(0, 160) }}</p>
            <div class="ann-foot">
              <small><i class="fa-regular fa-clock"></i> {{ new Date(a.published_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) }}</small>
              <span class="ann-read">Read more <i class="fa-solid fa-arrow-right"></i></span>
            </div>
          </RouterLink>
        </div>
      </div>
    </section>

    <!-- ABOUT / WELCOME — body bg (#f3f5f9) -->
    <section id="about" style="padding:72px 24px">
      <div class="max-w-[1080px] mx-auto">
        <span class="nis-eyebrow" style="font-size:13.6px; letter-spacing:1.632px">Welcome</span>
        <h2 class="nis-h2 mt-3 mb-4" style="font-size:35.84px; letter-spacing:-0.717px">A caring place to learn, grow and play</h2>
        <p style="max-width:64ch; margin-top:1rem; color:rgb(70,80,94); font-size:1.08rem; line-height:1.65">
          We nurture every learner academically, morally and spiritually — helping each child grow into a confident, responsible and God-fearing young person, from crèche through Junior High School.
        </p>

        <div class="grid gap-5 mt-10" style="grid-template-columns: repeat(auto-fit, minmax(230px, 1fr))">
          <div v-for="f in [
            { icon: 'M22 10v6M2 10l10-5 10 5-10 5zM6 12v5c3 3 9 3 12 0v-5', title: 'Caring, qualified teachers', body: 'Trained, dedicated teachers who know every child by name and help them do their best.' },
            { icon: 'M12 2l3 7h7l-5.5 4 2 7L12 17l-6.5 5 2-7L2 9h7z', title: 'Values-based education', body: 'A Seventh-day Adventist education that builds strong character and good values.' },
            { icon: 'M12 2l9 4v6c0 5-4 9-9 10-5-1-9-5-9-10V6l9-4z', title: 'Safe, nurturing campus', body: 'A secure, welcoming environment where children learn and play with confidence.' },
            { icon: 'M4 19V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v14M8 7h8M8 11h8M8 15h5', title: 'Strong foundations', body: 'A solid academic grounding and thorough BECE preparation for every pupil.' },
          ]" :key="f.title"
            class="bg-white border border-line-sub shadow-nis-card hover:shadow-nis-md transition"
            style="padding:1.5rem; border-radius:16px">
            <span class="inline-grid place-items-center text-brand" style="background:#eaeefb; border-radius:14px; width:52px; height:52px">
              <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path :d="f.icon"/></svg>
            </span>
            <h3 class="text-brand-dark" style="margin-top:1rem; margin-bottom:0.4rem; font-size:1.1rem; font-weight:650; letter-spacing:-0.4px">{{ f.title }}</h3>
            <p style="color:rgb(85,96,110); line-height:1.55; font-size:0.96rem">{{ f.body }}</p>
          </div>
        </div>
      </div>
    </section>

    <!-- PROGRAMS — lavender bg #eaeefb -->
    <section id="programs" style="background:#eaeefb; padding:72px 24px">
      <div class="max-w-[1080px] mx-auto">
        <span class="nis-eyebrow" style="font-size:13.6px; letter-spacing:1.632px">Our Programs</span>
        <h2 class="nis-h2 mt-3 mb-12" style="font-size:35.84px; letter-spacing:-0.717px">Education at every stage</h2>

        <div class="grid gap-6 mt-10" style="grid-template-columns: repeat(auto-fit, minmax(260px, 1fr))">
          <article class="bg-white border border-line-sub shadow-nis-card hover:shadow-nis-md transition" style="border-radius:18px; padding:30px">
            <div class="grid place-items-center text-white"
              style="background:linear-gradient(135deg,#f0a500,#e07b00); width:60px; height:60px; border-radius:16px">
              <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg>
            </div>
            <h3 class="mt-6 text-brand-dark" style="font-size:22px; font-weight:650; letter-spacing:-0.374px">Early Years</h3>
            <p class="text-good font-bold mb-3" style="font-size:14.5px">Crèche &amp; Kindergarten</p>
            <p class="text-ink-2" style="font-size:16px">Play-based learning that builds early literacy, numeracy and social skills in a warm, caring setting.</p>
          </article>

          <article class="bg-white border border-line-sub shadow-nis-card hover:shadow-nis-md transition" style="border-radius:18px; padding:30px">
            <div class="grid place-items-center text-white"
              style="background:linear-gradient(135deg,#1b2f86,#121f5c); width:60px; height:60px; border-radius:16px">
              <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v14"/><path d="M8 7h8M8 11h8M8 15h5"/></svg>
            </div>
            <h3 class="mt-6 text-brand-dark" style="font-size:22px; font-weight:650; letter-spacing:-0.374px">Primary School</h3>
            <p class="text-good font-bold mb-3" style="font-size:14.5px">Basic 1 – 6</p>
            <p class="text-ink-2" style="font-size:16px">A broad curriculum — English, Maths, Science, ICT and more — building confident, well-rounded learners.</p>
          </article>

          <article class="bg-white border border-line-sub shadow-nis-card hover:shadow-nis-md transition" style="border-radius:18px; padding:30px">
            <div class="grid place-items-center text-white"
              style="background:linear-gradient(135deg,#1f7a4d,#19633e); width:60px; height:60px; border-radius:16px">
              <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M22 10L12 5 2 10l10 5 10-5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/></svg>
            </div>
            <h3 class="mt-6 text-brand-dark" style="font-size:22px; font-weight:650; letter-spacing:-0.374px">Junior High</h3>
            <p class="text-good font-bold mb-3" style="font-size:14.5px">JHS 1 – 3</p>
            <p class="text-ink-2" style="font-size:16px">Focused teaching and thorough BECE preparation that sets students up for senior high and beyond.</p>
          </article>
        </div>
      </div>
    </section>

    <!-- ADMISSIONS — navy bg with white text -->
    <section id="admissions" class="text-white relative overflow-hidden" style="background:#121f5c; padding:72px 24px">
      <div class="max-w-[1080px] mx-auto relative z-10">
        <span class="font-extrabold uppercase tracking-eyebrow" style="font-size:13.6px; letter-spacing:1.632px; color:#9fd9bd">Admissions</span>
        <h2 class="font-extrabold text-white mt-3 mb-12" style="font-size:35.84px; letter-spacing:-0.717px">Joining is simple</h2>

        <div class="grid gap-6 mt-10" style="grid-template-columns: repeat(auto-fit, minmax(240px, 1fr))">
          <div v-for="s in steps" :key="s.n" class="flex gap-4">
            <span class="grid place-items-center text-white flex-shrink-0"
              style="background:rgba(255,255,255,0.14); border:1.5px solid rgba(255,255,255,0.4); width:42px; height:42px; border-radius:50%; font-size:17px; font-weight:800">
              {{ s.n }}
            </span>
            <div>
              <h3 class="mb-1 text-white" style="font-size:18.7px; font-weight:650">{{ s.title }}</h3>
              <p style="color:rgba(255,255,255,0.82); font-size:16px">{{ s.body }}</p>
            </div>
          </div>
        </div>

        <div class="mt-12 flex gap-3 flex-wrap">
          <a href="#apply" class="nis-btn nis-btn-green nis-btn-lg">Start your application</a>
          <button class="nis-btn nis-btn-outline nis-btn-lg" @click="signInClick">{{ auth.isAuthenticated ? 'Open the app' : 'Parent / staff sign in' }}</button>
        </div>
      </div>
    </section>

    <!-- FOOTER -->
    <footer id="contact" class="text-white/80" style="background:#0d1640; padding:48px 24px">
      <div class="max-w-[1080px] mx-auto grid md:grid-cols-3 gap-10">
        <div>
          <div class="flex items-center gap-3 mb-3">
            <img src="/img/app-logo.png" alt="NISDAS" class="h-9 w-9 rounded-full" />
            <span class="font-bold text-lg text-white">NISDAS</span>
          </div>
          <p class="text-white/60" style="font-size:15px">Learning, growing and playing together.</p>
        </div>
        <div>
          <h4 class="font-extrabold uppercase text-white mb-3 tracking-eyebrow" style="font-size:13px">Explore</h4>
          <ul class="space-y-1.5" style="font-size:15px">
            <li><a href="#about" class="hover:text-white">About</a></li>
            <li><a href="#programs" class="hover:text-white">Programs</a></li>
            <li><a href="#admissions" class="hover:text-white">Admissions</a></li>
            <li><a href="#" @click.prevent="signInClick" class="hover:text-white">{{ auth.isAuthenticated ? 'Open app' : 'Sign in' }}</a></li>
            <li><a href="#" class="hover:text-white" @click.prevent="openApply">Apply for admission</a></li>
            <li><RouterLink to="/privacy" class="hover:text-white">Privacy notice</RouterLink></li>
            <li><RouterLink to="/terms" class="hover:text-white">Terms of service</RouterLink></li>
          </ul>
        </div>
        <div>
          <h4 class="font-extrabold uppercase text-white mb-3 tracking-eyebrow" style="font-size:13px">Contact</h4>
          <p style="color:rgba(255,255,255,0.82); font-size:15px">Office: Mon – Fri, 7:00 AM – 4:00 PM</p>
        </div>
      </div>
      <div class="max-w-[1080px] mx-auto mt-10 pt-5 text-center text-white/50" style="border-top:1px solid rgba(255,255,255,0.1); font-size:14px">
        © {{ new Date().getFullYear() }} NISDAS. All rights reserved.
      </div>
    </footer>

    <AlertSignupModal :open="alertsOpen" @close="alertsOpen = false" />
  </div>
  
    <!-- Admission popover — opens from the header "Apply" button -->
    <Teleport to="body">
      <Transition name="popdown">
        <aside v-if="applyOpen" class="admission-popover" role="dialog" aria-label="Admission application">
          <header class="apply-drawer-brand">
            <div class="adb-top">
              <div class="adb-logo"><img src="/img/app-logo.png" alt="NISDAS" /></div>
              <div class="adb-name">
                <span class="adb-school">NISDAS <span class="adb-crumb">· Admission</span></span>
                <span class="adb-sub">Your progress is saved · Naylor International S.D.A School</span>
              </div>
              <button type="button" class="apply-drawer-close" aria-label="Close" @click="closeApply"><i class="fa-solid fa-xmark"></i></button>
            </div>
          </header>
          <div class="apply-popover-body">
            <ApplyView embed @close="closeApply" />
          </div>
        </aside>
      </Transition>
    </Teleport>



    <!-- Sign-in popover — opens from the header "Sign in" button -->
    <Teleport to="body">
      <Transition name="popdown">
        <aside v-if="signinOpen && !auth.isAuthenticated" class="signin-popover" role="dialog" aria-label="Sign in">
          <button type="button" class="apply-drawer-close signin-popover-close" aria-label="Close" @click="closeSignin"><i class="fa-solid fa-xmark"></i></button>
          <SignInView embed @close="closeSignin" @apply="openApply" />
        </aside>
      </Transition>
    </Teleport>
</template>

<style scoped>
/* ── tokens (nisdas.com) ─────────────────────────────────────── */
.nis-wrap { max-width: 1080px; margin: 0 auto; }

/* Header — brand hard left, everything else hard right */
.nis-nav { position: sticky; top: 0; z-index: 50; color: #fff; background: rgba(18,31,92,.92); backdrop-filter: blur(8px); }
.nis-nav-inner { height: 70px; padding: 0 32px; display: flex; align-items: center; justify-content: space-between; gap: 24px; width: 100%; }
@media (max-width: 640px) { .nis-nav-inner { padding: 0 16px; } }

.nis-brand { display: flex; align-items: center; gap: 12px; flex-shrink: 0; color: #fff; text-decoration: none; }
.nis-brand img { width: 40px; height: 40px; border-radius: 50%; box-shadow: 0 0 0 2px rgba(255,255,255,.12); }
.nis-brand span { font-weight: 800; font-size: 20px; letter-spacing: .3px; }

.nis-right { display: flex; align-items: center; gap: 20px; margin-left: auto; }

.nis-links { display: none; align-items: center; gap: 4px; }
.nis-links a {
  position: relative; display: inline-flex; align-items: center; height: 40px; padding: 0 12px; border-radius: 8px;
  color: rgba(255,255,255,.85); font-weight: 600; font-size: 15.5px; text-decoration: none; transition: color .14s, background .14s;
}
.nis-links a:hover { color: #fff; background: rgba(255,255,255,.08); }
/* understated active/hover underline, aligned to the text */
.nis-links a::after { content: ""; position: absolute; left: 12px; right: 12px; bottom: 6px; height: 2px; border-radius: 2px; background: #9fd9bd; transform: scaleX(0); transform-origin: left; transition: transform .18s; }
.nis-links a:hover::after { transform: scaleX(1); }

.nis-divider { display: none; width: 1px; height: 26px; background: rgba(255,255,255,.18); }

.nis-actions { display: flex; align-items: center; gap: 10px; }
.nis-actions .nis-btn { height: 40px; padding: 0 18px; }
.nis-burger { display: grid; place-items: center; width: 40px; height: 40px; border-radius: 10px; color: #fff; background: rgba(255,255,255,.08); }
.nis-burger:hover { background: rgba(255,255,255,.14); }

@media (min-width: 900px) {
  .nis-links, .nis-divider { display: flex; }
  .nis-burger { display: none; }
}
/* Between 900–1100px tighten the link spacing slightly so everything stays on one row */
@media (min-width: 900px) and (max-width: 1100px) {
  .nis-links a { padding: 0 9px; font-size: 15px; }
  .nis-right { gap: 14px; }
}

/* Mobile menu */
.nis-mobile { display: flex; flex-direction: column; padding: 8px 24px 18px; border-top: 1px solid rgba(255,255,255,.1); background: #121f5c; }
.nis-mobile a { color: #fff; font-weight: 600; font-size: 16px; padding: 12px 0; border-bottom: 1px solid rgba(255,255,255,.08); text-decoration: none; }
.nis-mobile-actions { display: flex; gap: 10px; padding-top: 14px; flex-wrap: wrap; }
.nis-mobile-actions .nis-btn { flex: 1; justify-content: center; }
.menu-enter-active, .menu-leave-active { transition: opacity .15s, transform .15s; }
.menu-enter-from, .menu-leave-to { opacity: 0; transform: translateY(-6px); }
@media (min-width: 900px) { .nis-mobile { display: none; } }

/* Buttons (exact nisdas.com geometry) */
.nis-btn { display: inline-flex; align-items: center; justify-content: center; white-space: nowrap; font-weight: 700; font-size: 16px; padding: 10px 18px; border-radius: 10px; text-decoration: none; transition: background .14s, color .14s, transform .14s, box-shadow .14s; }
.nis-btn-lg { padding: .85rem 1.6rem; font-size: 1rem; }
.nis-btn-white { background: #fff; color: #121f5c; box-shadow: 0 1px 2px rgba(16,24,40,.05); }
.nis-btn-white:hover { background: #eaeefb; }
.nis-btn-outline { background: transparent; color: #fff; border: 1.6px solid rgba(255,255,255,.65); }
.nis-btn-outline:hover { background: rgba(255,255,255,.1); }
.nis-btn-green { background: linear-gradient(135deg, #1f7a4d, #19633e); color: #fff; box-shadow: 0 10px 24px rgba(31,122,77,.4); }
.nis-btn-green:hover { transform: translateY(-1px); box-shadow: 0 14px 28px rgba(31,122,77,.45); }
/* On small screens hide the header "Sign in" text button (it lives in the menu) but keep Apply */
@media (max-width: 480px) { .nis-actions .nis-btn-outline { display: none; } }

/* Hero extras */
.nis-hero-sub { margin-top: 14px; text-align: center; color: rgba(255,255,255,.85); font-size: clamp(15px, 1.6vw, 19px); }
.nis-hero-cta { margin-top: 26px; display: flex; gap: 12px; justify-content: center; flex-wrap: wrap; }

/* Typography tokens */
.nis-eyebrow { display: inline-block; font-size: 13.6px; font-weight: 800; letter-spacing: 1.632px; text-transform: uppercase; color: #1f7a4d; }
.nis-h2 { font-size: 35.84px; font-weight: 800; letter-spacing: -0.717px; color: #121f5c; line-height: 1.15; }
@media (max-width: 640px) { .nis-h2 { font-size: 28px; } }

/* Announcements section — live notice board cards */
.see-all { display: inline-flex; align-items: center; gap: 6px; font-size: 13.5px; font-weight: 700; color: #2340b0; text-decoration: none; padding: 10px 18px; border: 1.5px solid #2340b0; border-radius: 10px; transition: background .15s, color .15s, gap .15s; }
.see-all:hover { background: #2340b0; color: #fff; gap: 10px; }
.ann-card { display: flex; flex-direction: column; gap: 10px; background: #fff; border: 1px solid #e3e8f0; border-radius: 14px; padding: 20px 22px 18px; text-decoration: none; color: inherit; transition: border-color .15s, box-shadow .15s, transform .08s; position: relative; overflow: hidden; }
.ann-card::before { content: ''; position: absolute; top: 0; left: 0; right: 0; height: 3px; background: var(--cat, #2340b0); }
.ann-card:hover { border-color: #2340b0; box-shadow: 0 10px 24px rgba(15,23,42,.08); transform: translateY(-1px); }
.ann-head { display: flex; justify-content: space-between; align-items: center; }
.ann-cat { display: inline-flex; align-items: center; gap: 6px; font-size: 10.5px; font-weight: 800; color: var(--cat, #2340b0); letter-spacing: .6px; text-transform: uppercase; }
.ann-cat i { font-size: 7px; }
.ann-pin { color: #f59e0b; font-size: 12px; }
.ann-card h3 { font-size: 17px; font-weight: 800; color: #0f1740; margin: 0; letter-spacing: -0.3px; line-height: 1.3; }
.ann-card p { font-size: 13.5px; color: #3a4459; line-height: 1.55; margin: 0; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.ann-foot { margin-top: auto; display: flex; justify-content: space-between; align-items: center; padding-top: 10px; border-top: 1px dashed #e3e8f0; }
.ann-foot small { font-size: 11px; color: #8d99bd; font-weight: 600; display: inline-flex; align-items: center; gap: 4px; }
.ann-read { font-size: 11.5px; font-weight: 800; color: #2340b0; display: inline-flex; align-items: center; gap: 4px; transition: gap .15s; }
.ann-card:hover .ann-read { gap: 8px; }

.ann-cta-row { display: inline-flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.alert-cta-home { font-size: 13.5px; font-weight: 700; color: #fff; background: linear-gradient(135deg, #0e7a44, #065f34); border: 0; padding: 10px 16px; border-radius: 10px; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; box-shadow: 0 8px 20px rgba(14,122,68,.22); transition: box-shadow .15s, transform .08s; }
.alert-cta-home:hover { box-shadow: 0 10px 24px rgba(14,122,68,.3); }
.alert-cta-home:active { transform: translateY(1px); }




/* ── Right-side Admission drawer ───────────────────────── */
.apply-backdrop { position:fixed; inset:0; background:rgba(8,12,38,.55); z-index:60; opacity:0; animation:appbd .18s ease-out forwards; }
@keyframes appbd { to { opacity:1; } }
.apply-drawer { position:fixed; top:0; right:0; bottom:0; width:min(680px, 100vw); background:#fff; z-index:61; box-shadow:-20px 0 60px rgba(8,12,38,.25); display:flex; flex-direction:column; transform:translateX(100%); animation:appslide .22s cubic-bezier(.2,.8,.25,1) forwards; }
@keyframes appslide { to { transform:translateX(0); } }
.apply-drawer-head { display:flex; align-items:center; justify-content:space-between; padding:18px 22px; border-bottom:1px solid #eef1f5; flex-shrink:0; }
.apply-drawer-brand { padding:12px 18px; border-bottom:1px solid #eef1f5; flex-shrink:0; background:#fff; }
.adb-top { display:flex; align-items:center; gap:12px; }
.adb-logo { width:36px; height:36px; border-radius:8px; background:#fff; display:grid; place-items:center; flex-shrink:0; overflow:hidden; border:1px solid #e4e7ec; }
.adb-logo img { width:100%; height:100%; object-fit:contain; padding:2px; }
.adb-name { flex:1; display:flex; flex-direction:column; min-width:0; }
.adb-school { font-size:14px; font-weight:800; color:#0f1724; letter-spacing:-.2px; line-height:1.2; }
.adb-crumb { font-weight:600; color:#5b6478; font-size:12.5px; }
.adb-sub { font-size:11px; color:#8a93a6; font-weight:500; margin-top:2px; }

.apply-saved { display:block; font-size:10.5px; font-weight:600; color:#1f7a4d; margin-top:4px; letter-spacing:.3px; text-transform:uppercase; }
.apply-drawer-head h3 { font-size:20px; font-weight:800; color:#0f1724; margin:0; letter-spacing:-.3px; }
.apply-drawer-close { background:transparent; border:0; width:30px; height:30px; border-radius:8px; color:#5b6478; cursor:pointer; display:grid; place-items:center; transition:background .15s, color .15s; }
.apply-drawer-close:hover { background:#f3f4f6; color:#0f1724; }
.apply-drawer-body { flex:1; overflow-y:auto; overflow-x:hidden; }
.body-noscroll { overflow:hidden; }
@media (max-width: 760px) { .apply-drawer { width:100vw; } }

.signin-drawer {
  width: min(440px, 100vw) !important;
  top: 90px !important;
  bottom: auto !important;
  right: 24px !important;
  height: auto !important;
  max-height: calc(100vh - 110px);
  border-radius: 14px !important;
  overflow: hidden;
  box-shadow: 0 24px 60px rgba(8,12,38,.30) !important;
}
@media (max-width: 480px) {
  .signin-drawer {
    width: 100vw !important;
    top: 0 !important;
    right: 0 !important;
    bottom: 0 !important;
    max-height: 100vh;
    border-radius: 0 !important;
  }
}



/* ── Sign-in popover — floats right under header, no backdrop ───────── */
.signin-popover { position:fixed; top:72px; right:24px; width:min(420px, 92vw); max-height:calc(100vh - 100px); overflow-y:auto; background:#fff; border-radius:14px; box-shadow: 0 24px 60px rgba(8,12,38,.30); z-index:70; }
.signin-popover::before { content:''; position:absolute; top:-9px; right:112px; width:16px; height:16px; background:#fff; transform:rotate(45deg); box-shadow: -2px -2px 4px rgba(8,12,38,.06); }
.signin-popover-close { position:absolute; top:12px; right:12px; z-index:2; }
.popdown-enter-active, .popdown-leave-active { transition: opacity .15s, transform .18s cubic-bezier(.2,.8,.25,1); }
.popdown-enter-from, .popdown-leave-to { opacity:0; transform: translateY(-10px) scale(.98); transform-origin: top right; }
@media (max-width: 760px) {
  .signin-popover { top:64px; right:8px; left:8px; width:auto; max-width:none; }
  .signin-popover::before { right:76px; }
}


/* ── Admission popover — floating under the header, same pattern as sign-in ─── */
.admission-popover { position:fixed; top:72px; right:24px; width:min(680px, 92vw); max-height:calc(100vh - 100px); overflow:hidden; background:#fff; border-radius:14px; box-shadow: 0 24px 60px rgba(8,12,38,.30); z-index:70; display:flex; flex-direction:column; }
.admission-popover::before { content:''; position:absolute; top:-9px; right:50px; width:16px; height:16px; background:#fff; transform:rotate(45deg); box-shadow: -2px -2px 4px rgba(8,12,38,.06); z-index:1; }
.admission-popover .apply-drawer-brand { position:relative; z-index:2; flex-shrink:0; }
.apply-popover-body { flex:1; overflow-y:auto; overflow-x:hidden; }
@media (max-width: 760px) {
  .admission-popover { top:64px; right:8px; left:8px; width:auto; max-width:none; }
  .admission-popover::before { right:30px; }
}

</style>
