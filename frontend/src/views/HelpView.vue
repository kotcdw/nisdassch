<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const query = ref('')

const activeId = ref('welcome')
onMounted(() => {
  const io = new IntersectionObserver(
    entries => {
      const visible = entries.filter(e => e.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)
      if (visible[0]) activeId.value = visible[0].target.id
    },
    { rootMargin: '-40% 0px -55% 0px', threshold: [0, 0.25, 0.5, 1] }
  )
  document.querySelectorAll<HTMLElement>('main section[id]').forEach(el => io.observe(el))
})

const sections = [
  { id: 'welcome',    label: 'Welcome',           icon: 'fa-regular fa-hand' },
  { id: 'first-steps',label: 'First steps',       icon: 'fa-solid fa-flag-checkered' },
  { id: 'students',   label: 'Students',          icon: 'fa-solid fa-user-graduate' },
  { id: 'enrolment',  label: 'Enrolment',         icon: 'fa-solid fa-id-card-clip' },
  { id: 'billing',    label: 'Billing & fees',    icon: 'fa-solid fa-money-bill-wave' },
  { id: 'canteen',    label: 'Canteen',           icon: 'fa-solid fa-utensils' },
  { id: 'reports',    label: 'Reports',           icon: 'fa-solid fa-file-csv' },
  { id: 'roles',      label: 'Roles & access',    icon: 'fa-solid fa-user-shield' },
  { id: 'messaging',  label: 'SMS messaging',     icon: 'fa-solid fa-envelope' },
  { id: 'security',   label: 'Security & backup', icon: 'fa-solid fa-shield-halved' },
  { id: 'troubleshooting', label: 'Troubleshooting', icon: 'fa-solid fa-triangle-exclamation' },
  { id: 'contact',    label: 'Contact',           icon: 'fa-regular fa-envelope' },
]

// Lightweight search over each section's label + body — filter the nav.
const filteredNav = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return sections
  // If any text in a section includes the query, keep it. Simple approach:
  // collect section text once, after mount.
  return sections.filter(s => {
    if (s.label.toLowerCase().includes(q)) return true
    const el = document.getElementById(s.id)
    return !!el && el.innerText.toLowerCase().includes(q)
  })
})
</script>

<template>
  <div class="help-page">
    <!-- Hero -->
    <header class="help-hero">
      <div class="hero-inner">
        <div class="brand-row">
          <div class="badge"><i class="fa-regular fa-circle-question"></i></div>
          <div>
            <small>Help Center · For School Administrators</small>
            <h1>How to run NISDAS</h1>
          </div>
        </div>
        <nav class="hero-nav">
          <RouterLink v-if="auth.isAuthenticated" to="/dashboard">Dashboard</RouterLink>
          <RouterLink to="/privacy">Privacy</RouterLink>
          <RouterLink to="/terms">Terms</RouterLink>
        </nav>
      </div>
      <div class="search-bar">
        <i class="fa-solid fa-magnifying-glass"></i>
        <input v-model="query" type="search" placeholder="Search help — e.g. canteen, reports, SMS, backup" />
      </div>
    </header>

    <div class="help-body">
      <!-- Sticky side-nav -->
      <aside class="help-nav" aria-label="Help sections">
        <ul>
          <li v-for="s in filteredNav" :key="s.id">
            <a :href="'#' + s.id" :class="{ on: activeId === s.id }">
              <i :class="s.icon"></i>
              <span>{{ s.label }}</span>
            </a>
          </li>
          <li v-if="!filteredNav.length" class="empty">No section matches "{{ query }}"</li>
        </ul>
        <div class="nav-foot">
          <a href="mailto:support@nisdas.edu.gh" class="pill"><i class="fa-regular fa-envelope"></i> Email the IT team</a>
        </div>
      </aside>

      <!-- Main -->
      <main>
        <section id="welcome">
          <h2>Welcome</h2>
          <p>This is the admin's quick reference. It covers the parts of NISDAS you touch most often — pupils, fees, canteen, reports, roles, and the practical "how do I…" questions. Skim the side nav or search above. When in doubt, email the IT team — the chip below the nav sends them a message.</p>
          <div class="cards">
            <RouterLink to="/dashboard" class="card">
              <i class="fa-solid fa-gauge-high"></i>
              <h4>Open the Dashboard</h4>
              <small>Today's snapshot</small>
            </RouterLink>
            <RouterLink to="/reports" class="card">
              <i class="fa-solid fa-file-csv"></i>
              <h4>Browse reports</h4>
              <small>Every exportable file</small>
            </RouterLink>
            <RouterLink to="/settings" class="card">
              <i class="fa-solid fa-gear"></i>
              <h4>School settings</h4>
              <small>Term, logo, branding</small>
            </RouterLink>
          </div>
        </section>

        <section id="first-steps">
          <h2>First steps on a fresh install</h2>
          <ol>
            <li>Sign in as the Super Administrator, then open <b>School settings</b> and fill in the school name, logo, address, phone, email and current academic year.</li>
            <li>Go to <b>Users &amp; Roles</b>: change the seed admin password immediately, then invite your head, bursar and teachers.</li>
            <li>Create your classes and link each class to a class teacher.</li>
            <li>Import pupils and guardians using <b>Students → Import</b>. Download the template, fill it in, and upload.</li>
            <li>Create <b>fee categories</b> under Billing and link them to classes, then post the first term's invoices.</li>
            <li>Send a small SMS test from Messaging to confirm your Hubtel credentials work.</li>
            <li>Run an end-to-end smoke test from the <b>PRE-GO-LIVE checklist</b> before switching DNS.</li>
          </ol>
        </section>

        <section id="students">
          <h2>Students</h2>
          <p>The Students page is the central directory. From there you can:</p>
          <ul>
            <li>Add one pupil — fill the form, assign a class, link a primary guardian.</li>
            <li>Import many pupils — use <b>Import</b>; the template matches our column order.</li>
            <li>Print ID cards — select pupils, click <b>ID cards</b>.</li>
            <li>Roll pupils over to the next class at the end of the year — <b>Rollover</b>.</li>
            <li>See a pupil's full profile — click a row; attendance, results, fees and documents are all there.</li>
          </ul>
          <div class="tip">
            <i class="fa-solid fa-lightbulb"></i>
            <p>Teachers only see pupils in their own class. The Head and School Administrator see every pupil. To change this, see <a href="#roles">Roles &amp; access</a>.</p>
          </div>
        </section>

        <section id="enrolment">
          <h2>Admissions &amp; enrolment</h2>
          <p>Families apply at <b>/apply</b>. Applications land in <b>Enquiries → Pipeline</b> as "Received", where the admissions office moves them through <i>Reviewed → Invited → Enrolled</i> (or <i>Rejected</i>).</p>
          <ul>
            <li>Review an application — open the row, read the student + guardian details, add internal notes.</li>
            <li>Issue an offer — click <b>Offer</b>; an SMS and email go out with the acceptance link.</li>
            <li>Once the guardian accepts, the application moves to <b>Enrolled</b>, which creates the pupil record in Students, with the admission number assigned automatically.</li>
            <li>Rejected applications are kept for 12 months then anonymised — see the <RouterLink to="/privacy#retention" target="_blank">Privacy notice</RouterLink> for retention rules.</li>
          </ul>
        </section>

        <section id="billing">
          <h2>Billing &amp; fees</h2>
          <p>NISDAS billing has three layers: <b>fee categories</b> (what you charge for), <b>invoices</b> (what a pupil owes), and <b>receipts</b> (what has been paid).</p>
          <ol>
            <li><b>Set up categories</b>: Billing → Categories → Add. Pick who it applies to (a whole class, or specific pupils), the amount, and the term.</li>
            <li><b>Post invoices</b>: Billing → Post. Pick a term and a category — one invoice per pupil is created in one click.</li>
            <li><b>Record payments</b>: Billing → Record. Enter the amount, method, and reference. Mobile-money payments through Hubtel are reconciled automatically.</li>
            <li><b>Debtors</b>: Billing → Debtors shows every pupil with an outstanding balance. Click <b>SMS reminder</b> to message all guardians at once.</li>
          </ol>
          <div class="tip">
            <i class="fa-solid fa-lightbulb"></i>
            <p>Scholarships and discounts reduce the invoice <i>before</i> it's posted. Create the discount under Billing → Discounts, link it to the pupil, then post. The discount appears on the receipt.</p>
          </div>
        </section>

        <section id="canteen">
          <h2>Canteen</h2>
          <p>Canteen is its own module so you can delegate it to a <b>canteen clerk</b> without opening the full accounts.</p>
          <ul>
            <li><b>Record a collection</b>: Canteen → Daily collections → <b>Record canteen money</b>. Enter the class, pupils served, and amount.</li>
            <li><b>See the day's takings</b>: Canteen → Canteen report shows per-day and per-class totals for a date range.</li>
            <li><b>Delegate to a clerk</b>: create a custom role under Users &amp; Roles granting only the <code>canteen</code> module. That user sees only the Canteen entry in the sidebar; no other accounts tabs.</li>
          </ul>
          <div class="tip">
            <i class="fa-solid fa-lightbulb"></i>
            <p>Canteen totals appear in both the Dashboard finance strip and the Analytics "Income &amp; expenses" tab so the Head can see them without opening Canteen directly.</p>
          </div>
        </section>

        <section id="reports">
          <h2>Reports</h2>
          <p>Every report in NISDAS lives under <RouterLink to="/reports">/reports</RouterLink>. There are 23 kinds across 6 groups: Students, Finance, Canteen, HR, Academics, and Compliance.</p>
          <ol>
            <li>Open <b>/reports</b>.</li>
            <li>Narrow by a date range if the report takes one (debtors and trial balance don't; cashbook and canteen sales do).</li>
            <li>Click the thumbnail to preview the report as a PDF in-app, or use the three-dot menu on each thumbnail to download it as <b>XLSX</b>, <b>DOCX</b>, <b>CSV</b> or <b>PDF</b> directly.</li>
          </ol>
          <div class="tip">
            <i class="fa-solid fa-lightbulb"></i>
            <p>Your role only sees the reports whose source module you have access to. If a report you expect is missing, ask the Super Administrator to grant you the matching module in <a href="#roles">Roles &amp; access</a>.</p>
          </div>
        </section>

        <section id="roles">
          <h2>Roles &amp; access</h2>
          <p>Access in NISDAS is <b>role-based and module-scoped</b>. There are built-in roles (Super Administrator, Head, Administrator, Bursar, Teacher, Parent, Student) and you can create unlimited <b>custom roles</b> that grant a specific combination of modules.</p>
          <ul>
            <li>Change what a built-in role can see: <b>Users &amp; Roles → Role access</b>. Tick or untick the modules the role may reach. "Reports" is treated as a top-level module — a role needs it before any individual report shows up.</li>
            <li>Create a custom role: same screen, <b>+ New role</b>. Name it ("Canteen clerk", "Admissions assistant", "Librarian"), pick which modules it includes, and save.</li>
            <li>Assign a user to a custom role: Users &amp; Roles → pick the user → set the custom role under "Role".</li>
            <li>The Super Administrator short-circuits every check; they always see everything.</li>
          </ul>
          <div class="tip">
            <i class="fa-solid fa-lightbulb"></i>
            <p>Our rule of thumb: when someone asks for access to something new, delegate the smallest module that lets them do it. Don't make them an Administrator just to record canteen money.</p>
          </div>
        </section>

        <section id="messaging">
          <h2>SMS &amp; email messaging</h2>
          <p>Hubtel sends SMS on the School's behalf. The messaging module shows:</p>
          <ul>
            <li><b>Campaigns</b> — bulk messages to a chosen audience (a class, debtors, all guardians).</li>
            <li><b>Templates</b> — reusable text with pupil placeholders (e.g. <code v-pre>Hello {{guardian_name}}, {{pupil_name}}&apos;s fee balance is GHS {{balance}}.</code>).</li>
            <li><b>Delivery log</b> — per-recipient delivery status. Failures come back from Hubtel within minutes.</li>
            <li><b>Usage</b> — month-by-month SMS counts and costs.</li>
          </ul>
          <div class="tip">
            <i class="fa-solid fa-lightbulb"></i>
            <p>Delivery failures are almost always a wrong number. Clean them up in Students, then re-send; the campaign remembers who already received it.</p>
          </div>
        </section>

        <section id="security">
          <h2>Security &amp; backups</h2>
          <ul>
            <li>Passwords are hashed and never readable, even by the Super Administrator. A lost password is reset, not retrieved.</li>
            <li>Sign-in is rate-limited to 10 attempts per minute per IP. Password-reset is limited to 5 per hour per IP.</li>
            <li>Every sensitive action is logged in <b>Audit trail</b> with the user, time and IP. Keep this read-only for all roles except Super Administrator.</li>
            <li>Backups run nightly at 02:00. Retention is 7 daily + 4 weekly + 12 monthly. See <b>Ops → Backups</b> for the last-run timestamp.</li>
            <li>In case of a data-breach, follow <RouterLink to="/privacy#breach" target="_blank">the breach-notification procedure</RouterLink> — notify the DPC and affected users as soon as reasonably practicable.</li>
          </ul>
        </section>

        <section id="troubleshooting">
          <h2>Troubleshooting</h2>
          <div class="tsh">
            <h4>"You don't have permission to do that"</h4>
            <p>Your role has not been given access to this screen. Open <a href="#roles">Roles &amp; access</a> or ask the Super Administrator to grant you the module in question.</p>
          </div>
          <div class="tsh">
            <h4>A report is missing from /reports</h4>
            <p>Your role may not have the module the report pulls from. Debtors needs Billing; Canteen reports need Canteen; Audit trail needs Audit. See <a href="#reports">Reports</a>.</p>
          </div>
          <div class="tsh">
            <h4>SMS isn't sending</h4>
            <p>Check <b>Messaging → Usage</b> to confirm the Hubtel account is active and has credit. Then check <b>Delivery log</b> — most failures are a bad phone number.</p>
          </div>
          <div class="tsh">
            <h4>Mobile-money payment made but not reflected</h4>
            <p>Hubtel usually reconciles within 2 minutes. If not, check Billing → Settings → Hubtel callback is correct. Give it <b>2 working days</b> before posting manually.</p>
          </div>
          <div class="tsh">
            <h4>A pupil is on the wrong class</h4>
            <p>Open the pupil → Edit → change the class. The change is logged in the audit trail. Any fees already posted stay under the old class until the next term.</p>
          </div>
          <div class="tsh">
            <h4>"The server answered with error 403"</h4>
            <p>You tried to do something your role does not allow. If it was unexpected, sign out and sign back in to pick up the latest role access.</p>
          </div>
        </section>

        <section id="contact">
          <h2>Contact IT</h2>
          <address>
            <b>NISDAS IT support</b><br>
            Email: <a href="mailto:support@nisdas.edu.gh">support@nisdas.edu.gh</a><br>
            Phone: +233 (0) 302 000 000 (ext. 101)<br>
            Hours: Mon – Fri, 7:30 AM – 5:00 PM
          </address>
          <p class="tip-note"><i class="fa-regular fa-lightbulb"></i> If you report an issue, include the screen you were on, the time it happened, and a screenshot. It helps us trace the audit log.</p>
        </section>

        <footer class="help-foot">
          © {{ new Date().getFullYear() }} Naylor International S.D.A School ·
          <RouterLink to="/privacy">Privacy</RouterLink> ·
          <RouterLink to="/terms">Terms</RouterLink>
        </footer>
      </main>
    </div>
  </div>
</template>

<style scoped>
.help-page { min-height: 100vh; background: #f6f8fc; color: var(--nis-ink); }

/* Hero */
.help-hero {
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

/* Body */
.help-body { max-width: 1120px; margin: 0 auto; padding: 36px 32px 60px; display: grid; grid-template-columns: 260px minmax(0, 1fr); gap: 44px; align-items: start; }

/* Sticky nav */
.help-nav { position: sticky; top: 24px; align-self: start; max-height: calc(100vh - 48px); overflow-y: auto; }
.help-nav ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
.help-nav li a { display: flex; align-items: center; gap: 10px; padding: 9px 12px; border-left: 2px solid transparent; font-size: 13px; font-weight: 600; color: var(--nis-ink-2); text-decoration: none; transition: color .15s, border-color .15s, background .15s; border-radius: 0 8px 8px 0; }
.help-nav li a:hover { color: var(--nis-navy); background: #eef2f8; }
.help-nav li a.on { color: var(--nis-navy); border-left-color: var(--nis-royal); background: #eef2f8; font-weight: 800; }
.help-nav li a i { width: 18px; text-align: center; color: var(--nis-muted); font-size: 13px; }
.help-nav li a.on i, .help-nav li a:hover i { color: var(--nis-royal); }
.help-nav li.empty { padding: 10px 12px; font-size: 12px; color: var(--nis-muted); font-style: italic; }
.nav-foot { margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--nis-line); }
.pill { display: inline-flex; align-items: center; gap: 8px; font-size: 12.5px; font-weight: 700; color: var(--nis-royal); text-decoration: none; padding: 9px 14px; border: 1px solid var(--nis-line-2); border-radius: 999px; }
.pill:hover { border-color: var(--nis-royal); background: #f1f5fd; }

/* Main */
main { min-width: 0; }
section { scroll-margin-top: 90px; background: #fff; border: 1px solid var(--nis-line); border-radius: 14px; padding: 28px 32px; margin-bottom: 16px; box-shadow: 0 2px 6px rgba(15,23,42,.03); }
section h2 { font-size: 22px; font-weight: 800; color: var(--nis-navy); margin: 0 0 14px; letter-spacing: -0.3px; display: flex; align-items: center; gap: 8px; }
section h2::before { content: ''; width: 4px; height: 20px; background: linear-gradient(180deg, #2340b0, #1b2f86); border-radius: 2px; }
section p, section li { font-size: 14px; line-height: 1.7; color: var(--nis-ink); margin: 0 0 10px; }
section a { color: var(--nis-royal); font-weight: 600; text-decoration: none; }
section a:hover { text-decoration: underline; }
section ul, section ol { padding-left: 22px; margin: 0 0 10px; }
section ul li, section ol li { margin-bottom: 6px; }
section code { background: #f1f5f9; color: var(--nis-navy); padding: 1px 6px; border-radius: 4px; font-size: 12.5px; font-family: ui-monospace, 'SF Mono', Consolas, monospace; }

/* Welcome cards */
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-top: 16px; }
.card { background: #f8fafc; border: 1px solid var(--nis-line); border-radius: 12px; padding: 18px; text-decoration: none; display: flex; flex-direction: column; gap: 4px; transition: border-color .15s, box-shadow .15s, transform .08s; }
.card:hover { border-color: var(--nis-royal); box-shadow: 0 8px 20px rgba(15,23,42,.08); transform: translateY(-1px); }
.card i { width: 36px; height: 36px; border-radius: 10px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; display: grid; place-items: center; font-size: 15px; margin-bottom: 8px; }
.card h4 { font-size: 14px; font-weight: 800; color: var(--nis-navy); margin: 0; }
.card small { font-size: 12px; color: var(--nis-muted); }

/* Tip block */
.tip { background: #fff8e6; border: 1px solid #fde8b0; border-left: 4px solid #f59e0b; border-radius: 10px; padding: 14px 16px; display: flex; gap: 12px; margin-top: 10px; }
.tip i { color: #b26a00; margin-top: 2px; font-size: 14px; }
.tip p { font-size: 13px; color: var(--nis-ink-2); margin: 0; line-height: 1.55; }
.tip-note { font-size: 12.5px; color: var(--nis-muted); margin-top: 14px; display: flex; align-items: center; gap: 8px; }

/* Troubleshooting */
.tsh { background: #f8fafc; border: 1px solid var(--nis-line); border-radius: 10px; padding: 14px 16px; margin-bottom: 10px; }
.tsh h4 { font-size: 13.5px; font-weight: 800; color: var(--nis-navy); margin: 0 0 6px; }
.tsh p { font-size: 13px; color: var(--nis-ink-2); margin: 0; line-height: 1.55; }

address { font-style: normal; font-size: 14px; line-height: 1.75; color: var(--nis-ink-2); background: #f1f5f9; padding: 14px 18px; border-radius: 10px; }

.help-foot { text-align: center; margin-top: 10px; font-size: 12px; color: var(--nis-muted); padding: 24px 0; }
.help-foot a { color: var(--nis-muted); text-decoration: none; }
.help-foot a:hover { color: var(--nis-navy); }

/* Responsive */
@media (max-width: 960px) {
  .help-body { grid-template-columns: 1fr; gap: 20px; padding: 24px 20px 40px; }
  .help-nav { position: static; max-height: none; overflow: visible; background: #fff; border: 1px solid var(--nis-line); border-radius: 12px; padding: 12px; }
  .help-nav ul { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 2px; }
  .nav-foot { display: none; }
  .hero-inner { padding: 28px 20px 16px; }
  .brand-row h1 { font-size: 22px; }
  .search-bar { padding: 0 20px 20px; }
  section { padding: 22px 20px; }
}
</style>
