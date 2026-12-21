<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '@/lib/api'
import { errMsg } from '@/lib/toast'

const effectiveDate = 'December 2026'
const dpcRef = 'NISDAS/DP/2026'

// Request form state (data subject rights)
const req = ref({ kind: 'access', full_name: '', relation: '', email: '', phone: '', detail: '' })
const busy = ref(false)
const sent = ref(false)
const err = ref('')

async function submitRequest() {
  if (!req.value.full_name.trim() || (!req.value.email.trim() && !req.value.phone.trim())) return
  busy.value = true; err.value = ''
  try {
    await api.post('/public/data-request/', req.value)
    sent.value = true
  } catch (e: any) {
    err.value = errMsg(e, "We couldn't record your request right now. Please email dpo@nisdas.edu.gh instead.")
  } finally { busy.value = false }
}

// Scroll-spy for the section nav
const activeId = ref('overview')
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
  { id: 'overview',    label: 'At a glance' },
  { id: 'who',         label: 'Who we are' },
  { id: 'principles',  label: 'Act 843 principles' },
  { id: 'what',        label: 'What we collect' },
  { id: 'lawful',      label: 'Lawful basis' },
  { id: 'sharing',     label: 'Who sees it' },
  { id: 'children',    label: "Children's data" },
  { id: 'retention',   label: 'How long we keep it' },
  { id: 'security',    label: 'Security' },
  { id: 'cross-border',label: 'Cross-border transfers' },
  { id: 'rights',      label: 'Your rights' },
  { id: 'request',     label: 'Exercise your rights' },
  { id: 'breach',      label: 'Breach notification' },
  { id: 'complain',    label: 'Complaints to the DPC' },
  { id: 'contact',     label: 'Contact' },
]
</script>

<template>
  <div class="legal-page">
    <!-- Hero -->
    <header class="legal-hero">
      <div class="hero-inner">
        <div class="brand-row">
          <div class="badge"><i class="fa-solid fa-shield-halved"></i></div>
          <div>
            <small>Privacy notice · Issued under the Data Protection Act, 2012 (Act 843)</small>
            <h1>How NISDAS handles your personal data</h1>
          </div>
        </div>
        <nav class="hero-nav">
          <RouterLink to="/">Home</RouterLink>
          <RouterLink to="/terms">Terms</RouterLink>
          <RouterLink to="/apply">Apply</RouterLink>
        </nav>
      </div>
      <div class="meta-bar">
        <span><b>Effective:</b> {{ effectiveDate }}</span>
        <span><b>Reference:</b> {{ dpcRef }}</span>
        <span><b>Controller:</b> Naylor International S.D.A School, Accra, Ghana</span>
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
          <RouterLink to="/terms" class="pill"><i class="fa-regular fa-file-lines"></i> Read the Terms</RouterLink>
        </div>
      </aside>

      <!-- Main -->
      <main>
        <section id="overview">
          <h2>At a glance</h2>
          <p>Naylor International S.D.A School ("NISDAS", "we", "the School") collects the minimum personal data needed to run the school, keep children safe, bill fees, meet government obligations, and communicate with families. This notice explains what we collect, why, for how long, who else sees it, and the rights you have under Ghana's <b>Data Protection Act, 2012 (Act 843)</b>.</p>
          <div class="pill-grid">
            <div class="pill-stat"><i class="fa-solid fa-user-shield"></i><div><b>Lawful</b><span>Under Act 843 §20</span></div></div>
            <div class="pill-stat"><i class="fa-solid fa-key"></i><div><b>Role-based</b><span>Need-to-know access</span></div></div>
            <div class="pill-stat"><i class="fa-solid fa-lock"></i><div><b>Encrypted</b><span>In transit and at rest</span></div></div>
            <div class="pill-stat"><i class="fa-solid fa-ghana"></i><div><b>Hosted in Ghana</b><span>Primary servers</span></div></div>
          </div>
        </section>

        <section id="who">
          <h2>Who we are</h2>
          <p>NISDAS is the <b>data controller</b> for the personal data in this system. Our data-protection contact is the <b>Data Protection Officer (DPO)</b>, whose email is <a href="mailto:dpo@nisdas.edu.gh">dpo@nisdas.edu.gh</a>. The School is registered with the Ghana Data Protection Commission (DPC) as a data controller, registration <b>{{ dpcRef }}</b>, in line with Sections 27–28 of Act 843.</p>
          <p>Any cloud, SMS or payment provider that processes personal data on our behalf acts as a <b>data processor</b> under our written instructions and is listed in <a href="#sharing">Who sees it</a>.</p>
        </section>

        <section id="principles">
          <h2>The eight data-protection principles we follow</h2>
          <p>Sections 17–28 of Act 843 set out eight principles. We apply them like this:</p>
          <ol class="principles">
            <li><b>Accountability</b> — the School is answerable for every use of personal data and keeps a Record of Processing Activities.</li>
            <li><b>Lawfulness</b> — we process personal data only on a lawful basis listed in <a href="#lawful">Lawful basis</a>.</li>
            <li><b>Specification of purpose</b> — each category of data is collected for a stated purpose. We do not quietly repurpose it.</li>
            <li><b>Compatibility of further processing</b> — if we later need the data for a new purpose, we check it is compatible with the original purpose and tell you.</li>
            <li><b>Quality of information</b> — we keep records accurate. You can correct anything wrong via <a href="#request">a data-subject request</a>.</li>
            <li><b>Openness</b> — this notice is published, written in plain words, and linked from every screen that collects data.</li>
            <li><b>Data security safeguards</b> — technical and organisational measures protect the data, described under <a href="#security">Security</a>.</li>
            <li><b>Data subject participation</b> — you can see what we hold, correct it, object, or ask us to delete it, as described under <a href="#rights">Your rights</a>.</li>
          </ol>
        </section>

        <section id="what">
          <h2>What personal data we collect</h2>
          <p>We collect only what is necessary. The main categories are:</p>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Category</th><th>Examples</th><th>Who it's about</th></tr></thead>
              <tbody>
                <tr><td>Identity &amp; contact</td><td>Full name, date of birth, sex, admission number, address, phone, email</td><td>Pupil, guardian, staff</td></tr>
                <tr><td>Academic record</td><td>Class, subjects, attendance, exam scores, homework, teacher comments</td><td>Pupil</td></tr>
                <tr><td>Billing &amp; payments</td><td>Fees charged, discounts, receipts, mobile-money reference, bank reference</td><td>Guardian (payer)</td></tr>
                <tr><td>Health &amp; safeguarding</td><td>Allergies, medical conditions declared at enrolment, emergency contact</td><td>Pupil</td></tr>
                <tr><td>Images</td><td>ID-card photograph, consented event photographs</td><td>Pupil, staff</td></tr>
                <tr><td>Account &amp; security</td><td>Sign-in email, hashed password, sign-in times, IP address, consent timestamp</td><td>Any signed-in user</td></tr>
                <tr><td>Communications</td><td>SMS and email we send on the School's behalf, delivery receipts</td><td>Guardian, staff</td></tr>
                <tr><td>Staff employment</td><td>Role, department, salary, SSNIT, next of kin, leave balance</td><td>Staff</td></tr>
              </tbody>
            </table>
          </div>
          <p>We do <b>not</b> collect biometric data, political views, religious beliefs, sexual orientation, or trade-union membership. If we ever need to, we will update this notice first and ask for explicit consent, as required by Section 37 of Act 843 for sensitive data.</p>
        </section>

        <section id="lawful">
          <h2>Our lawful basis for each category</h2>
          <p>Section 20 of Act 843 allows processing only on one of six lawful bases. For each thing we do with your data, we rely on the basis set out below:</p>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Activity</th><th>Lawful basis (Act 843 §20)</th></tr></thead>
              <tbody>
                <tr><td>Enrol and educate a pupil</td><td>Performance of a contract with the guardian</td></tr>
                <tr><td>Keep a pupil safe on campus</td><td>Protection of a legitimate interest of the data subject</td></tr>
                <tr><td>Bill fees and receive payment</td><td>Performance of a contract &amp; legitimate interest</td></tr>
                <tr><td>Submit returns to the Ghana Education Service and WAEC</td><td>Compliance with a legal obligation</td></tr>
                <tr><td>Prevent fraud and misuse of the system</td><td>Legitimate interest</td></tr>
                <tr><td>Send event photographs or marketing material</td><td>Your explicit opt-in consent (withdrawable)</td></tr>
                <tr><td>Share data with payment providers (Hubtel &amp; banks)</td><td>Necessary to perform the fee-payment contract</td></tr>
              </tbody>
            </table>
          </div>
        </section>

        <section id="sharing">
          <h2>Who sees your data</h2>
          <p>Access inside NISDAS is <b>strictly role-based</b>: a class teacher sees only their own class, the accounts office sees only billing records, and so on. The Head and School Administrator see everything in the exercise of their legal duty.</p>
          <p>We never sell personal data. We share it only with:</p>
          <ul>
            <li><b>Payment processors</b> — Hubtel Ghana Ltd and the relevant bank — to collect fees. They see the payer's name, phone and amount only.</li>
            <li><b>SMS provider</b> — Hubtel Ghana Ltd — to deliver attendance alerts, fee reminders and school notices.</li>
            <li><b>Email provider</b> — the School's own SMTP mailbox at Hostinger — for password-reset and transactional email.</li>
            <li><b>Cloud hosting</b> — Hostinger — stores and runs the system on our behalf. Primary servers are located in Ghana; backups may be copied to secure storage in other African Union regions.</li>
            <li><b>Government bodies</b> — Ghana Education Service, WAEC, Ghana Revenue Authority, SSNIT — only where law requires.</li>
            <li><b>Our auditors and legal advisors</b> — in confidence, where strictly necessary for professional advice or audit.</li>
          </ul>
        </section>

        <section id="children">
          <h2>Children's data</h2>
          <p>Most of the people in NISDAS are children. Under Act 843, a pupil under 18 is a child, and processing their data needs special care. Our rules:</p>
          <ul>
            <li>Pupils <b>under 13</b> are not issued sign-in accounts of their own. Their data is accessed by staff on their behalf and by the primary guardian through the family portal.</li>
            <li>Pupils aged 13–17 may have a limited pupil portal account to read their own class schedule, homework and results. They cannot change personal data on their record.</li>
            <li>Pupil photographs are never published outside the School without written consent of the primary guardian.</li>
            <li>We never send targeted commercial messages to pupils. Messages reach pupils only through their guardian's phone number.</li>
          </ul>
        </section>

        <section id="retention">
          <h2>How long we keep personal data</h2>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Record</th><th>Kept</th><th>Why</th></tr></thead>
              <tbody>
                <tr><td>Full pupil record</td><td>While enrolled</td><td>Needed to teach the child</td></tr>
                <tr><td>Academic transcript &amp; attendance summary</td><td>10 years after leaving</td><td>To verify certificates and references</td></tr>
                <tr><td>Financial records (invoices, receipts, payroll)</td><td>6 years</td><td>Section 69, Internal Revenue Act &amp; audit</td></tr>
                <tr><td>Staff employment file</td><td>6 years after leaving</td><td>Tax, SSNIT, reference letters</td></tr>
                <tr><td>Enquiries (unsuccessful applications)</td><td>12 months</td><td>In case the family re-applies</td></tr>
                <tr><td>Sign-in logs &amp; audit trail</td><td>12 months</td><td>Security review and breach investigation</td></tr>
                <tr><td>CCTV footage (if any)</td><td>30 days unless flagged</td><td>Incident review</td></tr>
                <tr><td>Marketing consent</td><td>Until withdrawn</td><td>Honour your choice</td></tr>
              </tbody>
            </table>
          </div>
          <p>After the retention period we either delete the record or anonymise it so it can no longer identify anyone.</p>
        </section>

        <section id="security">
          <h2>Security safeguards</h2>
          <p>We follow the security principle of Act 843 §28 with these measures:</p>
          <ul>
            <li>Passwords stored as a one-way PBKDF2 hash — no staff member, including Claude or administrators, can read yours.</li>
            <li>All traffic to and from the system is encrypted end-to-end over HTTPS (TLS 1.2+) with HSTS enabled for a full year.</li>
            <li>Access is by role and every sensitive action is logged with the user, the time and the IP address.</li>
            <li>Rate limits protect against password guessing; sign-in from a new device sends an email alert.</li>
            <li>Databases are backed up daily to encrypted storage; backups are kept 7 daily + 4 weekly + 12 monthly.</li>
            <li>Staff are trained annually in data protection and safeguarding.</li>
          </ul>
        </section>

        <section id="cross-border">
          <h2>Transfers outside Ghana</h2>
          <p>Primary data processing happens on servers located in Ghana. Backups may be copied to secure cloud regions outside Ghana for disaster recovery. Any such transfer is covered by Section 47 of Act 843 — we only transfer to recipients that provide an adequate level of data protection and under contractual safeguards. You can request the list of countries where backups currently reside at <a href="mailto:dpo@nisdas.edu.gh">dpo@nisdas.edu.gh</a>.</p>
        </section>

        <section id="rights">
          <h2>Your rights under Act 843</h2>
          <p>Sections 33 to 39 of the Data Protection Act give you the following rights. You may exercise any of them free of charge.</p>
          <div class="rights-grid">
            <div class="right"><h4><i class="fa-regular fa-eye"></i> Right to be informed</h4><p>You get this notice at the moment of collection, and before any change of purpose.</p></div>
            <div class="right"><h4><i class="fa-regular fa-folder-open"></i> Right of access</h4><p>Ask what we hold about you or your child and receive a copy within 40 days.</p></div>
            <div class="right"><h4><i class="fa-solid fa-pen"></i> Right of correction</h4><p>Correct anything inaccurate, incomplete or misleading.</p></div>
            <div class="right"><h4><i class="fa-regular fa-trash-can"></i> Right of deletion</h4><p>Ask us to erase data we no longer need to keep.</p></div>
            <div class="right"><h4><i class="fa-regular fa-hand"></i> Right to object</h4><p>Object to a particular use of your data — marketing, for example.</p></div>
            <div class="right"><h4><i class="fa-solid fa-ban"></i> Right to prevent automated decisions</h4><p>We do not make solely-automated decisions about you; if we ever do, you can ask that a person review it.</p></div>
            <div class="right"><h4><i class="fa-solid fa-scale-balanced"></i> Right to complain</h4><p>Lodge a complaint with us or with the Data Protection Commission.</p></div>
            <div class="right"><h4><i class="fa-solid fa-xmark"></i> Right to withdraw consent</h4><p>Where consent is our basis, you can withdraw it at any time with no penalty.</p></div>
          </div>
        </section>

        <section id="request">
          <h2>Exercise your rights</h2>
          <p>Use this form to ask us to show, correct, delete or restrict your data. We acknowledge every request within 48 hours and respond within 40 days, as Act 843 §35 requires.</p>
          <div v-if="sent" class="success-card">
            <div class="success-ic"><i class="fa-solid fa-circle-check"></i></div>
            <h3>Request received</h3>
            <p>Our DPO will email you at the address you provided. If it's urgent, call the admissions office — Mon – Fri, 7:00 AM – 4:00 PM.</p>
            <button type="button" class="link-btn" @click="sent = false; req = { kind: 'access', full_name: '', relation: '', email: '', phone: '', detail: '' }">Submit another</button>
          </div>
          <form v-else class="request-form" @submit.prevent="submitRequest" novalidate>
            <div class="field">
              <label>What would you like us to do?</label>
              <div class="kind-row">
                <label v-for="k in [
                  { v: 'access',     l: 'Show me my data' },
                  { v: 'correction', l: 'Correct a record' },
                  { v: 'deletion',   l: 'Delete a record' },
                  { v: 'objection',  l: 'Object to a use' },
                  { v: 'withdraw',   l: 'Withdraw consent' },
                ]" :key="k.v" class="chip" :class="{ on: req.kind === k.v }">
                  <input type="radio" :value="k.v" v-model="req.kind" />
                  <span>{{ k.l }}</span>
                </label>
              </div>
            </div>

            <div class="row-2">
              <div class="field">
                <label>Your full name</label>
                <input v-model="req.full_name" required placeholder="Mr. / Mrs. / Ms. …" />
              </div>
              <div class="field">
                <label>Your relation to the data subject</label>
                <input v-model="req.relation" placeholder="e.g. Parent of Ama · Teacher · Staff · Self" />
              </div>
            </div>

            <div class="row-2">
              <div class="field">
                <label>Email</label>
                <input v-model="req.email" type="email" placeholder="you@example.com" />
              </div>
              <div class="field">
                <label>Phone</label>
                <input v-model="req.phone" type="tel" placeholder="024 123 4567" />
              </div>
            </div>

            <div class="field">
              <label>Tell us what you need (optional)</label>
              <textarea v-model="req.detail" rows="4" maxlength="1000" placeholder="Please include the pupil's full name and admission number if the request is about your child."></textarea>
            </div>

            <p v-if="err" class="err">{{ err }}</p>

            <button type="submit" class="submit" :disabled="busy || !req.full_name.trim() || (!req.email.trim() && !req.phone.trim())">
              <i v-if="busy" class="fa-solid fa-circle-notch fa-spin"></i>
              <i v-else class="fa-solid fa-paper-plane"></i>
              {{ busy ? 'Sending…' : 'Send request' }}
            </button>
          </form>
        </section>

        <section id="breach">
          <h2>Breach notification</h2>
          <p>If there is a personal-data breach that is likely to affect you adversely, we will notify you and the Data Protection Commission as soon as reasonably practicable, as Section 31 of Act 843 requires. The notification will explain what happened, what data was involved, what we are doing about it, and what you can do to protect yourself.</p>
        </section>

        <section id="complain">
          <h2>How to complain to the DPC</h2>
          <p>You may complain to the Data Protection Commission at any time, independently of whatever you decide to do with us:</p>
          <address>
            <b>Data Protection Commission</b><br>
            C636/3 Boundary Road, East Legon, Accra<br>
            P.O. Box CT 2825, Cantonments, Accra<br>
            Phone: +233 (0) 302 222 929 / +233 (0) 302 222 930<br>
            Email: <a href="mailto:info@dataprotection.org.gh">info@dataprotection.org.gh</a><br>
            Web: <a href="https://www.dataprotection.org.gh" target="_blank" rel="noopener">www.dataprotection.org.gh</a>
          </address>
        </section>

        <section id="contact">
          <h2>Contact us</h2>
          <address>
            <b>Data Protection Officer</b><br>
            Naylor International S.D.A School<br>
            Email: <a href="mailto:dpo@nisdas.edu.gh">dpo@nisdas.edu.gh</a><br>
            Phone: +233 (0) 302 000 000<br>
            Address: Accra, Ghana
          </address>
          <p class="updates-note"><i class="fa-regular fa-bell"></i> We update this page when anything material changes. The "Effective" date at the top says when the current text took effect. If a change affects you, we'll notify you through NISDAS.</p>
        </section>

        <footer class="legal-foot">
          © {{ new Date().getFullYear() }} Naylor International S.D.A School · Protected under the Data Protection Act, 2012 (Act 843) ·
          <RouterLink to="/terms">Terms</RouterLink> ·
          <RouterLink to="/">Home</RouterLink>
        </footer>
      </main>
    </div>
  </div>
</template>

<style scoped>
.legal-page { min-height: 100vh; background: #f6f8fc; color: var(--nis-ink); }

/* ── Hero ───────────────────────────────────── */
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

/* ── Body layout ────────────────────────────── */
.legal-body { max-width: 1120px; margin: 0 auto; padding: 40px 32px 60px; display: grid; grid-template-columns: 240px minmax(0, 1fr); gap: 48px; align-items: start; }

/* Sticky nav */
.legal-nav { position: sticky; top: 24px; align-self: start; max-height: calc(100vh - 48px); overflow-y: auto; }
.legal-nav ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
.legal-nav li a { display: block; padding: 7px 10px; border-left: 2px solid transparent; font-size: 13px; font-weight: 600; color: var(--nis-muted); text-decoration: none; transition: color .15s, border-color .15s, background .15s; border-radius: 0 6px 6px 0; }
.legal-nav li a:hover { color: var(--nis-navy); background: #eef2f8; }
.legal-nav li a.on { color: var(--nis-navy); border-left-color: var(--nis-royal); background: #eef2f8; font-weight: 800; }
.nav-foot { margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--nis-line); }
.pill { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; font-weight: 700; color: var(--nis-royal); text-decoration: none; padding: 7px 12px; border: 1px solid var(--nis-line-2); border-radius: 999px; }
.pill:hover { border-color: var(--nis-royal); background: #f1f5fd; }

/* Main content */
main { min-width: 0; }
section { scroll-margin-top: 90px; background: #fff; border: 1px solid var(--nis-line); border-radius: 14px; padding: 28px 32px; margin-bottom: 16px; box-shadow: 0 2px 6px rgba(15,23,42,.03); }
section h2 { font-size: 20px; font-weight: 800; color: var(--nis-navy); margin: 0 0 14px; letter-spacing: -0.3px; display: flex; align-items: center; gap: 8px; }
section h2::before { content: ''; width: 4px; height: 20px; background: linear-gradient(180deg, #2340b0, #1b2f86); border-radius: 2px; }
section p, section li { font-size: 14px; line-height: 1.7; color: var(--nis-ink); margin: 0 0 10px; }
section a { color: var(--nis-royal); font-weight: 600; text-decoration: none; }
section a:hover { text-decoration: underline; }
section ul, section ol { padding-left: 22px; margin: 0 0 10px; }
section ul li, section ol li { margin-bottom: 6px; }

/* At-a-glance pills */
.pill-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; margin-top: 16px; }
.pill-stat { display: flex; align-items: center; gap: 12px; padding: 12px 14px; background: #eef2f8; border-radius: 10px; }
.pill-stat i { width: 36px; height: 36px; border-radius: 10px; background: #fff; color: var(--nis-royal); display: grid; place-items: center; font-size: 15px; }
.pill-stat b { display: block; font-size: 13.5px; font-weight: 800; color: var(--nis-navy); }
.pill-stat span { font-size: 11.5px; color: var(--nis-muted); }

/* Principles */
.principles { counter-reset: p; list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 10px; }
.principles li { counter-increment: p; position: relative; padding: 12px 14px 12px 42px; background: #f8fafc; border: 1px solid var(--nis-line); border-radius: 10px; font-size: 13px; line-height: 1.55; }
.principles li::before { content: counter(p); position: absolute; left: 10px; top: 12px; width: 22px; height: 22px; border-radius: 50%; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; display: grid; place-items: center; font-size: 11px; font-weight: 800; }

/* Table */
.table-wrap { overflow-x: auto; margin: 0 -4px 10px; }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
thead th { text-align: left; font-size: 11.5px; font-weight: 800; letter-spacing: .6px; text-transform: uppercase; color: var(--nis-muted); padding: 10px 12px; border-bottom: 2px solid var(--nis-line); background: #f8fafc; }
tbody td { padding: 10px 12px; border-bottom: 1px solid var(--nis-line); vertical-align: top; }
tbody tr:last-child td { border-bottom: 0; }
tbody tr:hover td { background: #f8fafc; }

/* Rights grid */
.rights-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; }
.right { padding: 14px 16px; background: #f8fafc; border: 1px solid var(--nis-line); border-radius: 10px; }
.right h4 { font-size: 13.5px; font-weight: 800; color: var(--nis-navy); margin: 0 0 6px; display: flex; align-items: center; gap: 8px; }
.right h4 i { color: var(--nis-royal); width: 20px; text-align: center; }
.right p { font-size: 12.5px; line-height: 1.5; color: var(--nis-muted); margin: 0; }

/* Request form */
.request-form { background: #f8fafc; border: 1px solid var(--nis-line); border-radius: 12px; padding: 20px 24px; margin-top: 10px; }
.field { margin-bottom: 14px; }
.field label { display: block; font-size: 11.5px; font-weight: 700; color: var(--nis-ink-2); text-transform: uppercase; letter-spacing: .5px; margin-bottom: 6px; }
.field input, .field textarea { width: 100%; height: 42px; padding: 0 12px; border: 1.5px solid var(--nis-line-2); border-radius: 10px; font: inherit; font-size: 14px; color: var(--nis-ink); background: #fff; }
.field textarea { height: auto; padding: 10px 12px; min-height: 90px; line-height: 1.5; resize: vertical; }
.field input:focus, .field textarea:focus { outline: 2px solid rgba(35,64,176,.2); border-color: var(--nis-royal); }
.row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }

.kind-row { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { position: relative; padding: 8px 14px; border: 1.5px solid var(--nis-line-2); border-radius: 999px; font-size: 13px; font-weight: 700; color: var(--nis-ink-2); cursor: pointer; background: #fff; transition: all .15s; }
.chip:hover { border-color: var(--nis-royal); color: var(--nis-royal); }
.chip.on { background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; border-color: #1b2f86; }
.chip input { position: absolute; opacity: 0; pointer-events: none; }

.err { background: #fdecec; color: #c62828; font-size: 12.5px; padding: 10px 14px; border-radius: 8px; margin: 0 0 12px; font-weight: 600; }
.submit { width: auto; height: 44px; padding: 0 22px; border: 0; border-radius: 10px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; font: inherit; font-size: 14px; font-weight: 700; cursor: pointer; display: inline-flex; align-items: center; gap: 8px; box-shadow: 0 8px 20px rgba(27,47,134,.25); }
.submit:disabled { opacity: .5; cursor: not-allowed; box-shadow: none; }
.success-card { padding: 28px; text-align: center; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 12px; }
.success-ic { width: 54px; height: 54px; border-radius: 16px; background: linear-gradient(135deg, #0e7a44, #065f34); color: #fff; display: inline-grid; place-items: center; font-size: 24px; margin-bottom: 10px; box-shadow: 0 10px 22px rgba(14,122,68,.22); }
.success-card h3 { font-size: 18px; color: var(--nis-navy); margin: 0 0 6px; font-weight: 800; }
.success-card p { font-size: 13px; color: var(--nis-ink-2); margin: 0 0 8px; }
.link-btn { background: transparent; border: 0; font: inherit; font-size: 12.5px; color: var(--nis-royal); font-weight: 700; cursor: pointer; }
.link-btn:hover { text-decoration: underline; }

address { font-style: normal; font-size: 14px; line-height: 1.75; color: var(--nis-ink-2); background: #f1f5f9; padding: 14px 18px; border-radius: 10px; }
.updates-note { margin-top: 14px; font-size: 12.5px; color: var(--nis-muted); display: flex; align-items: center; gap: 8px; }

.legal-foot { text-align: center; margin-top: 10px; font-size: 12px; color: var(--nis-muted); padding: 24px 0; }
.legal-foot a { color: var(--nis-muted); text-decoration: none; }
.legal-foot a:hover { color: var(--nis-navy); }

/* Responsive */
@media (max-width: 960px) {
  .legal-body { grid-template-columns: 1fr; gap: 20px; padding: 24px 20px 40px; }
  .legal-nav { position: static; max-height: none; overflow: visible; background: #fff; border: 1px solid var(--nis-line); border-radius: 12px; padding: 12px; }
  .legal-nav ul { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 2px; }
  .nav-foot { display: none; }
  .hero-inner { padding: 28px 20px; }
  .brand-row h1 { font-size: 22px; }
  .meta-bar { padding: 8px 20px; font-size: 11px; gap: 16px; }
  section { padding: 22px 20px; }
  .row-2 { grid-template-columns: 1fr; }
}
</style>
