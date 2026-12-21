<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

const effectiveDate = 'December 2026'
const versionRef = 'NISDAS/TOS/2026-12'

const activeId = ref('parties')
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
  { id: 'parties',    label: 'Who these are between' },
  { id: 'account',    label: 'Your account' },
  { id: 'security',   label: 'Keeping it secure' },
  { id: 'acceptable', label: 'Acceptable use' },
  { id: 'content',    label: 'Content you enter' },
  { id: 'fees',       label: 'Fees & payments' },
  { id: 'messages',   label: 'SMS & email' },
  { id: 'uptime',     label: 'Availability' },
  { id: 'liability',  label: 'Our liability' },
  { id: 'privacy',    label: 'Privacy' },
  { id: 'changes',    label: 'Changes' },
  { id: 'law',        label: 'Governing law' },
  { id: 'contact',    label: 'Contact' },
]
</script>

<template>
  <div class="legal-page">
    <!-- Hero -->
    <header class="legal-hero">
      <div class="hero-inner">
        <div class="brand-row">
          <div class="badge"><i class="fa-regular fa-file-lines"></i></div>
          <div>
            <small>Terms of service · Agreement with the School</small>
            <h1>Terms of using NISDAS</h1>
          </div>
        </div>
        <nav class="hero-nav">
          <RouterLink to="/">Home</RouterLink>
          <RouterLink to="/privacy">Privacy</RouterLink>
          <RouterLink to="/apply">Apply</RouterLink>
        </nav>
      </div>
      <div class="meta-bar">
        <span><b>Effective:</b> {{ effectiveDate }}</span>
        <span><b>Version:</b> {{ versionRef }}</span>
        <span><b>Operator:</b> Naylor International S.D.A School, Accra, Ghana</span>
      </div>
    </header>

    <div class="legal-body">
      <!-- Sticky side-nav -->
      <aside class="legal-nav" aria-label="Section navigation">
        <ul>
          <li v-for="s in sections" :key="s.id">
            <a :href="'#' + s.id" :class="{ on: activeId === s.id }">{{ s.label }}</a>
          </li>
        </ul>
        <div class="nav-foot">
          <RouterLink to="/privacy" class="pill"><i class="fa-solid fa-shield-halved"></i> Read the Privacy notice</RouterLink>
        </div>
      </aside>

      <main>
        <section id="parties">
          <h2>1 · Who these terms are between</h2>
          <p>These terms are between you ("you", "the user") and <b>Naylor International Seventh-day Adventist School</b> ("the School", "we"). "NISDAS" means the School Management System provided at this address and operated by the School. By signing in to NISDAS you accept these terms.</p>
        </section>

        <section id="account">
          <h2>2 · Who can use NISDAS, and your account</h2>
          <p>NISDAS is for the School's own staff, teachers, pupils and guardians. Accounts are issued by the School administrator. You may not transfer, share or sell your account. If you leave the School, your access will be withdrawn.</p>
          <ul>
            <li>Your account is personal. Everything done through it counts as done by you.</li>
            <li>You must give accurate contact details and keep them up to date.</li>
            <li>The School may suspend or close an account if it has reason to believe it's being misused.</li>
          </ul>
        </section>

        <section id="security">
          <h2>3 · Keeping your account secure</h2>
          <ul>
            <li>Pick a strong password. Keep it to yourself; do not write it where others can see it.</li>
            <li>Sign out on shared devices.</li>
            <li>Tell the administrator immediately if you think someone else has used your account, or if you have lost your phone.</li>
            <li>Do not share one-time codes (SMS passcodes or password-reset links) with anyone, even someone who says they're from the School.</li>
          </ul>
        </section>

        <section id="acceptable">
          <h2>4 · Acceptable use</h2>
          <p>You agree <b>not</b> to:</p>
          <ul>
            <li>Look at or copy data about other pupils, staff or guardians that you are not meant to see as part of your role.</li>
            <li>Upload malware, try to break the security of the system, or interfere with its running.</li>
            <li>Send abusive, harassing, discriminatory or dishonest content to anyone through NISDAS.</li>
            <li>Use NISDAS to send unsolicited commercial messages or anything unlawful under Ghanaian law.</li>
            <li>Reverse-engineer or copy any part of the software for use outside the School.</li>
            <li>Use any part of NISDAS to train an external AI model without the School's written permission.</li>
          </ul>
          <p>Serious breaches may be reported to the Ghana Police Service and will lead to loss of access and, for staff, disciplinary action.</p>
        </section>

        <section id="content">
          <h2>5 · Content you put in</h2>
          <p>You remain responsible for content you enter — a comment on a report, a note on a pupil, a message to a guardian. You confirm that you have the right to enter it and that it is accurate to the best of your knowledge. The School may remove or edit content that breaks these terms or the law.</p>
        </section>

        <section id="fees">
          <h2>6 · Fees and payments</h2>
          <p>NISDAS collects school fees on the School's behalf. Mobile-money and bank-card payments go through a licensed payment provider. Transactions are shown in your statement once confirmed by the provider.</p>
          <p>If a payment is debited from your account but not reflected in NISDAS within <b>two working days</b>, contact the Accounts office with the transaction reference. Refunds follow the School's own policy and are not handled inside NISDAS.</p>
        </section>

        <section id="messages">
          <h2>7 · SMS and email</h2>
          <p>The School may send you SMS messages (e.g. fee reminders, attendance alerts, school news) to the mobile number on file. Standard network charges may apply.</p>
          <p>You can ask the School to stop promotional messages at any time; essential messages (e.g. fee balance, safeguarding, exam notices) will continue so long as your child is enrolled.</p>
        </section>

        <section id="uptime">
          <h2>8 · Availability</h2>
          <p>We work to keep NISDAS available during school hours but we cannot promise it will always be available. Maintenance and outages are possible. We will give reasonable notice of planned downtime when we can.</p>
        </section>

        <section id="liability">
          <h2>9 · Our liability</h2>
          <p>Except where the law does not permit limiting liability (for example for fraud or death caused by negligence), the School's liability under these terms is limited to the sum paid by you to the School in the preceding six months. We are not responsible for loss caused by your own account being misused because you shared it or kept your password poorly.</p>
        </section>

        <section id="privacy">
          <h2>10 · Privacy</h2>
          <p>Our handling of personal data is described in the <RouterLink to="/privacy#overview">Privacy notice</RouterLink>, which forms part of these terms. In particular, see <RouterLink to="/privacy#rights">your rights under Act 843</RouterLink> and how to <RouterLink to="/privacy#request">exercise them</RouterLink>.</p>
        </section>

        <section id="changes">
          <h2>11 · Changes</h2>
          <p>We may update these terms. If a change affects your rights or duties materially, we will notify you through NISDAS before the change takes effect. Continuing to use NISDAS after the effective date means you accept the new version.</p>
        </section>

        <section id="law">
          <h2>12 · Governing law</h2>
          <p>These terms are governed by the laws of the Republic of Ghana. Disputes will be dealt with by the Ghanaian courts, without prejudice to the School's right to seek urgent relief in any competent court.</p>
        </section>

        <section id="contact">
          <h2>13 · Contact us</h2>
          <address>
            <b>Naylor International S.D.A School</b><br>
            Email: admin@nisdas.edu.gh<br>
            Phone: +233 (0) 302 000 000<br>
            Accra, Ghana
          </address>
        </section>

        <footer class="legal-foot">
          © {{ new Date().getFullYear() }} Naylor International S.D.A School ·
          <RouterLink to="/privacy">Privacy</RouterLink> ·
          <RouterLink to="/">Home</RouterLink>
        </footer>
      </main>
    </div>
  </div>
</template>

<style scoped>
.legal-page { min-height: 100vh; background: #f6f8fc; color: var(--nis-ink); }

.legal-hero {
  background:
    linear-gradient(135deg, rgba(15,23,64,0.92) 0%, rgba(27,47,134,0.86) 55%, rgba(35,64,176,0.80) 100%),
    url('/img/school.jpg') center/cover no-repeat;
  color: #fff;
  position: relative;
}
.hero-inner { max-width: 1120px; margin: 0 auto; padding: 44px 32px 36px; display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; flex-wrap: wrap; }
.brand-row { display: flex; align-items: flex-start; gap: 16px; }
.badge { width: 54px; height: 54px; border-radius: 15px; background: #fff; color: #1b2f86; display: grid; place-items: center; font-size: 22px; box-shadow: 0 12px 26px rgba(0,0,0,.25); flex-shrink: 0; }
.brand-row small { font-size: 11px; font-weight: 800; letter-spacing: 1.5px; text-transform: uppercase; color: #79f3cf; display: block; margin-bottom: 8px; }
.brand-row h1 { font-size: 30px; font-weight: 800; margin: 0; letter-spacing: -0.5px; line-height: 1.15; max-width: 620px; }
.hero-nav { display: flex; gap: 6px; }
.hero-nav a { font-size: 12.5px; color: #fff; text-decoration: none; font-weight: 700; padding: 8px 14px; border-radius: 8px; border: 1px solid rgba(255,255,255,.22); transition: background .15s; }
.hero-nav a:hover { background: rgba(255,255,255,.14); }
.meta-bar { background: rgba(0,0,0,.25); backdrop-filter: blur(6px); padding: 10px 32px; display: flex; gap: 32px; flex-wrap: wrap; font-size: 12px; max-width: 1120px; margin: 0 auto; }
.meta-bar span { color: rgba(255,255,255,.82); }
.meta-bar b { font-weight: 700; color: #fff; margin-right: 4px; }

.legal-body { max-width: 1120px; margin: 0 auto; padding: 40px 32px 60px; display: grid; grid-template-columns: 240px minmax(0, 1fr); gap: 48px; align-items: start; }

.legal-nav { position: sticky; top: 24px; align-self: start; max-height: calc(100vh - 48px); overflow-y: auto; }
.legal-nav ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
.legal-nav li a { display: block; padding: 7px 10px; border-left: 2px solid transparent; font-size: 13px; font-weight: 600; color: var(--nis-muted); text-decoration: none; transition: color .15s, border-color .15s, background .15s; border-radius: 0 6px 6px 0; }
.legal-nav li a:hover { color: var(--nis-navy); background: #eef2f8; }
.legal-nav li a.on { color: var(--nis-navy); border-left-color: var(--nis-royal); background: #eef2f8; font-weight: 800; }
.nav-foot { margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--nis-line); }
.pill { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 700; color: var(--nis-royal); text-decoration: none; padding: 7px 12px; border: 1px solid var(--nis-line-2); border-radius: 999px; }
.pill:hover { border-color: var(--nis-royal); background: #f1f5fd; }

main { min-width: 0; }
section { scroll-margin-top: 90px; background: #fff; border: 1px solid var(--nis-line); border-radius: 14px; padding: 28px 32px; margin-bottom: 16px; box-shadow: 0 2px 6px rgba(15,23,42,.03); }
section h2 { font-size: 20px; font-weight: 800; color: var(--nis-navy); margin: 0 0 14px; letter-spacing: -0.3px; display: flex; align-items: center; gap: 8px; }
section h2::before { content: ''; width: 4px; height: 20px; background: linear-gradient(180deg, #2340b0, #1b2f86); border-radius: 2px; }
section p, section li { font-size: 14px; line-height: 1.7; color: var(--nis-ink); margin: 0 0 10px; }
section a { color: var(--nis-royal); font-weight: 600; text-decoration: none; }
section a:hover { text-decoration: underline; }
section ul, section ol { padding-left: 22px; margin: 0 0 10px; }
section ul li, section ol li { margin-bottom: 6px; }

address { font-style: normal; font-size: 14px; line-height: 1.75; color: var(--nis-ink-2); background: #f1f5f9; padding: 14px 18px; border-radius: 10px; }

.legal-foot { text-align: center; margin-top: 10px; font-size: 12px; color: var(--nis-muted); padding: 24px 0; }
.legal-foot a { color: var(--nis-muted); text-decoration: none; }
.legal-foot a:hover { color: var(--nis-navy); }

@media (max-width: 960px) {
  .legal-body { grid-template-columns: 1fr; gap: 20px; padding: 24px 20px 40px; }
  .legal-nav { position: static; max-height: none; overflow: visible; background: #fff; border: 1px solid var(--nis-line); border-radius: 12px; padding: 12px; }
  .legal-nav ul { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 2px; }
  .nav-foot { display: none; }
  .hero-inner { padding: 28px 20px; }
  .brand-row h1 { font-size: 22px; }
  .meta-bar { padding: 8px 20px; font-size: 11px; gap: 16px; }
  section { padding: 22px 20px; }
}
</style>
