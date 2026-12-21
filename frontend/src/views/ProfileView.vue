<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '@/lib/api'
import TotpSetup from '@/components/app/TotpSetup.vue'
import { useAuthStore } from '@/stores/auth'
import { useToast, errMsg } from '@/lib/toast'
import PageHeader from '@/components/app/PageHeader.vue'
import ExportMenu from '@/components/app/ExportMenu.vue'
import { exportDoc } from '@/lib/download'

const auth = useAuthStore(); const toast = useToast()
const me = computed(() => auth.user)
const isSuper = computed(() => !!(me.value as any)?.is_super_admin)
const canManageUsers = computed(() => isSuper.value || (me.value?.modules || []).includes('users'))

type Tab = 'profile' | 'users' | 'access' | 'admin' | 'security'
const tab = ref<Tab>('profile')
const tabs = computed(() => ([
  { id: 'profile', label: 'My details', icon: 'fa-id-card', show: true },
  { id: 'admin', label: 'Administration', icon: 'fa-sliders', show: (me.value?.modules || []).some(m => ['settings', 'integrations', 'import'].includes(m)) },
  { id: 'users', label: 'Users & roles', icon: 'fa-users-gear', show: canManageUsers.value },
  { id: 'access', label: 'Module access', icon: 'fa-shield-halved', show: canManageUsers.value },
  { id: 'security', label: 'Security', icon: 'fa-key', show: true },
] as const).filter(t => t.show))

/* ── My payslips (shown only to staff who have any) ─────────── */
const mySlips = ref<any[]>([]); const slipBusy = ref(0)
async function loadSlips() {
  try { const { data } = await api.get('/payslips/mine/'); mySlips.value = Array.isArray(data) ? data : [] } catch { mySlips.value = [] }
}
const ghsFmt = (v: any) => 'GHS ' + Number(v || 0).toLocaleString('en-GH', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
async function downloadSlip(s: any, format: string = 'pdf') {
  if (slipBusy.value) return
  slipBusy.value = s.id
  try { await exportDoc(`/payslips/${s.id}/pdf/`, format, {}, `payslip-${s.period}`) }
  catch (e) { toast.error(errMsg(e, 'Could not download the payslip.')) } finally { slipBusy.value = 0 }
}
onMounted(loadSlips)

/* ── My details ─────────────────────────────────────────────── */
const form = ref({ full_name: '', phone: '' })
const savingMe = ref(false); const avatarFile = ref<File | null>(null); const avatarPreview = ref('')
const pw = ref({ current_password: '', new_password: '', confirm: '' })
const savingPw = ref(false)

function pickAvatar(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  avatarFile.value = f; avatarPreview.value = URL.createObjectURL(f)
}
async function saveMe() {
  savingMe.value = true
  try {
    const body = new FormData()
    body.append('full_name', form.value.full_name)
    body.append('phone', form.value.phone)
    if (avatarFile.value) body.append('avatar', avatarFile.value)
    const { data } = await api.patch('/auth/profile/', body)
    auth.user = { ...(auth.user as any), ...data }
    avatarFile.value = null
    toast.success('Your details are saved')
  } catch (e) { toast.error(errMsg(e)) } finally { savingMe.value = false }
}
async function changePassword() {
  if (pw.value.new_password !== pw.value.confirm) { toast.error('The two new passwords do not match.'); return }
  savingPw.value = true
  try {
    const { data } = await api.post('/auth/profile/', { current_password: pw.value.current_password, new_password: pw.value.new_password })
    pw.value = { current_password: '', new_password: '', confirm: '' }
    toast.success(data.detail)
  } catch (e) { toast.error(errMsg(e)) } finally { savingPw.value = false }
}

/* ── Users & roles ──────────────────────────────────────────── */
const users = ref<any[]>([]); const roles = ref<any[]>([]); const usersLoaded = ref(false)
const busyUser = ref<number | 0>(0)
const blank = { full_name: '', email: '', phone: '', role: 'teacher', password: '' }
const draft = ref({ ...blank }); const adding = ref(false); const creating = ref(false)
const resetFor = ref<any>(null); const resetPw = ref('')

async function loadUsers() {
  if (!canManageUsers.value) return
  try {
    const { data } = await api.get('/users/manage/')
    users.value = data.users; roles.value = data.roles; customRoles.value = data.custom_roles || []; usersLoaded.value = true
    if (!grid.value) loadGrid()
  } catch (e) { toast.error(errMsg(e)) }
}
async function createUser() {
  if (!draft.value.full_name.trim() || !draft.value.email.trim()) { toast.error('A name and an email address are required.'); return }
  creating.value = true
  try {
    const { data } = await api.post('/users/manage/', draft.value)
    users.value = [...users.value, data].sort((a, b) => a.full_name.localeCompare(b.full_name))
    draft.value = { ...blank }; adding.value = false
    toast.success(`${data.full_name} can now sign in as ${data.role_label}.`)
  } catch (e) { toast.error(errMsg(e)) } finally { creating.value = false }
}
async function patchUser(u: any, body: any) {
  busyUser.value = u.id
  try {
    const { data } = await api.patch(`/users/manage/${u.id}/`, body)
    Object.assign(u, data)
    toast.success(`${data.full_name} updated`)
    if (u.id === me.value?.id) await auth.hydrate()
  } catch (e) { toast.error(errMsg(e)); await loadUsers() } finally { busyUser.value = 0 }
}
async function doReset() {
  if (!resetFor.value || !resetPw.value) return
  busyUser.value = resetFor.value.id
  try {
    const { data } = await api.post(`/users/manage/${resetFor.value.id}/`, { password: resetPw.value })
    toast.success(data.detail); resetFor.value = null; resetPw.value = ''
  } catch (e) { toast.error(errMsg(e)) } finally { busyUser.value = 0 }
}

/* ── Custom roles ───────────────────────────────────────────── */
const customRoles = ref<any[]>([]); const crBusy = ref(0); const crOpen = ref<number>(0)
const crDraft = ref({ name: '', base_role: 'teacher', description: '' })
const baseRoles = computed(() => roles.value.filter((r: any) => !['superadmin', 'parent', 'student'].includes(r.value)))
async function createCustomRole() {
  if (!crDraft.value.name.trim()) { toast.error('Give the role a name, e.g. Accounts Clerk.'); return }
  crBusy.value = -1
  try {
    const { data } = await api.post('/users/custom-roles/', crDraft.value)
    customRoles.value = [...customRoles.value, data]; crDraft.value = { name: '', base_role: 'teacher', description: '' }; crOpen.value = data.id
    toast.success(`${data.name} created with the ${data.base_role_label} modules. Adjust them below.`)
  } catch (e) { toast.error(errMsg(e)) } finally { crBusy.value = 0 }
}
function crToggle(r: any, key: string) { r.modules = r.modules.includes(key) ? r.modules.filter((m: string) => m !== key) : [...r.modules, key] }
async function saveCustomRole(r: any) {
  crBusy.value = r.id
  try { Object.assign(r, (await api.patch(`/users/custom-roles/${r.id}/`, { name: r.name, description: r.description, base_role: r.base_role, modules: r.modules })).data); toast.success(`${r.name} saved`); await loadUsers() }
  catch (e) { toast.error(errMsg(e)) } finally { crBusy.value = 0 }
}
async function deleteCustomRole(r: any) {
  if (!window.confirm(`Delete the ${r.name} role? Its ${r.users} user(s) go back to the ${r.base_role_label} role.`)) return
  crBusy.value = r.id
  try { await api.delete(`/users/custom-roles/${r.id}/`); customRoles.value = customRoles.value.filter(x => x.id !== r.id); toast.success('Role deleted'); await loadUsers() }
  catch (e) { toast.error(errMsg(e)) } finally { crBusy.value = 0 }
}

/* ── Module access grid ─────────────────────────────────────── */
const grid = ref<any>(null); const savingRole = ref('')
const groups = computed<{ name: string; modules: any[] }[]>(() => {
  const out: Record<string, any[]> = {}
  for (const m of grid.value?.modules || []) (out[m.group] ||= []).push(m)
  return Object.entries(out).map(([name, modules]) => ({ name, modules }))
})
async function loadGrid() {
  if (!canManageUsers.value) return
  try { grid.value = (await api.get('/users/role-access/')).data } catch (e) { toast.error(errMsg(e)) }
}
const held = (role: any, key: string) => (role.modules || []).includes(key)
function toggle(role: any, key: string) {
  if (role.locked || !isSuper.value) return
  role.modules = held(role, key) ? role.modules.filter((m: string) => m !== key) : [...role.modules, key]
}
async function saveRole(role: any) {
  savingRole.value = role.value
  try {
    await api.put('/users/role-access/', { role: role.value, modules: role.modules })
    toast.success(`${role.label} — ${role.modules.length} module(s) granted`)
    if (role.value === me.value?.role) await auth.hydrate()
  } catch (e) { toast.error(errMsg(e)) } finally { savingRole.value = '' }
}
async function resetRole(role: any) {
  savingRole.value = role.value
  try {
    const { data } = await api.delete('/users/role-access/', { data: { role: role.value } })
    role.modules = data.modules
    toast.success(`${role.label} put back to the shipped default`)
  } catch (e) { toast.error(errMsg(e)) } finally { savingRole.value = '' }
}

/* Administration shortcuts — these used to sit in the sidebar. */
const ADMIN_LINKS = [
  { to: '/settings', key: 'settings', icon: 'fa-school', title: 'School settings', blurb: 'School profile, campuses, academic years and terms, programs and classes, fee items, the grading scale and report-card weighting.' },
  { to: '/integrations', key: 'integrations', icon: 'fa-plug', title: 'Integrations', blurb: 'Hubtel SMS and mobile-money credentials, email delivery, webhooks and the connection health of each service.' },
  { to: '/import', key: 'import', icon: 'fa-file-arrow-up', title: 'Bulk import', blurb: 'Bring in students, staff, classes and fee records from spreadsheets, documents or scans, with a preview before anything is saved.' },
]
const adminLinks = computed(() => ADMIN_LINKS.filter(l => isSuper.value || (me.value?.modules || []).includes(l.key)))

function openTab(t: Tab) {
  tab.value = t
  if (t === 'users' && !usersLoaded.value) loadUsers()
  if (t === 'access' && !grid.value) loadGrid()
}
onMounted(() => {
  form.value = { full_name: me.value?.full_name || '', phone: me.value?.phone || '' }
})
</script>

<template>
  <div>
    <PageHeader eyebrow="Account" title="User profile"
      :subtitle="`${me?.full_name || ''} · ${(me as any)?.role_label || me?.role || ''}${isSuper ? ' · full access' : ''}`" />

    <nav class="tabs">
      <button v-for="t in tabs" :key="t.id" :class="{ on: tab === t.id }" @click="openTab(t.id as Tab)">
        <i class="fa-solid" :class="t.icon"></i>{{ t.label }}
      </button>
    </nav>

    <!-- ───────── My details ───────── -->
    <template v-if="tab === 'profile'">
      <div class="two">
        <section class="ui-card pad">
          <h3 class="ui-h2">Your details</h3>
          <div class="avatar-row">
            <span class="av">
              <img v-if="avatarPreview || me?.avatar" :src="avatarPreview || me?.avatar || ''" alt="" />
              <template v-else>{{ auth.initials }}</template>
            </span>
            <div>
              <label class="ui-btn ui-btn-ghost sm"><i class="fa-solid fa-camera"></i> Change photo
                <input type="file" accept="image/*" hidden @change="pickAvatar" /></label>
              <p class="ui-hint">A square picture works best. It shows on your account menu and on anything you sign off.</p>
            </div>
          </div>
          <label class="fld"><span>Full name</span><input class="ui-input" v-model="form.full_name" /></label>
          <label class="fld"><span>Phone</span><input class="ui-input" v-model="form.phone" placeholder="024 123 4567" /></label>
          <label class="fld"><span>Email (your sign-in)</span><input class="ui-input" :value="me?.email" disabled /></label>
          <label class="fld"><span>Role</span><input class="ui-input" :value="(me as any)?.role_label || me?.role" disabled /></label>
          <div class="actions">
            <button class="ui-btn ui-btn-primary" :disabled="savingMe" @click="saveMe">
              <span v-if="savingMe" class="ui-spin"></span><template v-else>Save details</template>
            </button>
          </div>
        </section>

        <div class="col">
          <section class="ui-card pad">
            <h3 class="ui-h2">Change your password</h3>
            <label class="fld"><span>Current password</span><input class="ui-input" type="password" autocomplete="current-password" v-model="pw.current_password" /></label>
            <label class="fld"><span>New password</span><input class="ui-input" type="password" autocomplete="new-password" v-model="pw.new_password" /></label>
            <label class="fld"><span>Repeat the new password</span><input class="ui-input" type="password" autocomplete="new-password" v-model="pw.confirm" /></label>
            <div class="actions">
              <button class="ui-btn ui-btn-primary" :disabled="savingPw || !pw.current_password || !pw.new_password" @click="changePassword">
                <span v-if="savingPw" class="ui-spin"></span><template v-else>Change password</template>
              </button>
            </div>
          </section>

          <section v-if="mySlips.length" class="ui-card pad">
            <h3 class="ui-h2">My payslips</h3>
            <div v-for="s in mySlips" :key="s.id" class="myslip">
              <span><b>{{ s.period }}</b> · net {{ ghsFmt(s.net) }}</span>
              <ExportMenu look="btn" label="Payslip" :formats="['pdf', 'docx', 'print']" :disabled="!!slipBusy && slipBusy !== s.id" :busy="slipBusy === s.id" @pick="f => downloadSlip(s, f)" />
            </div>
          </section>

          <section class="ui-card pad">
            <h3 class="ui-h2">What you can reach</h3>
            <p class="ui-hint mb">
              <template v-if="isSuper">As Super Administrator you hold every module, and you are the only one who can grant them to others.</template>
              <template v-else>Your role decides this. Ask the Super Administrator if you need something that isn't here.</template>
            </p>
            <div class="chips">
              <span v-for="m in me?.modules || []" :key="m" class="chip">{{ m }}</span>
            </div>
          </section>
        </div>
      </div>
    </template>

    <!-- ───────── Administration ───────── -->
    <template v-else-if="tab === 'admin'">
      <div class="cards">
        <RouterLink v-for="l in adminLinks" :key="l.to" :to="l.to" class="ui-card link">
          <span class="ico"><i class="fa-solid" :class="l.icon"></i></span>
          <b>{{ l.title }}</b>
          <p>{{ l.blurb }}</p>
          <small>Open <i class="fa-solid fa-arrow-right"></i></small>
        </RouterLink>
      </div>
      <p v-if="!adminLinks.length" class="ui-hint">Your role has not been granted any administration tools.</p>
    </template>

    <!-- ───────── Users & roles ───────── -->
    <template v-else-if="tab === 'users'">
      <div class="bar">
        <button v-if="isSuper" class="ui-btn ui-btn-primary" @click="adding = !adding">
          <i class="fa-solid" :class="adding ? 'fa-xmark' : 'fa-user-plus'"></i> {{ adding ? 'Cancel' : 'Add a user' }}
        </button>
      </div>

      <section v-if="adding && isSuper" class="ui-card pad newuser">
        <h3 class="ui-h2">New account</h3>
        <div class="grid4">
          <label class="fld"><span>Full name</span><input class="ui-input" v-model="draft.full_name" placeholder="Ama Mensah" /></label>
          <label class="fld"><span>Email</span><input class="ui-input" type="email" v-model="draft.email" placeholder="ama@nisdas.edu.gh" /></label>
          <label class="fld"><span>Phone</span><input class="ui-input" v-model="draft.phone" placeholder="024 123 4567" /></label>
          <label class="fld"><span>Role</span>
            <div class="ui-select-wrap"><select class="ui-select" v-model="draft.role"><option v-for="r in roles" :key="r.value" :value="r.value">{{ r.label }}</option></select></div>
          </label>
          <label class="fld"><span>First password</span><input class="ui-input" type="password" autocomplete="new-password" v-model="draft.password" /></label>
        </div>
        <p class="ui-hint">They sign in with the email and this password, and can change the password themselves afterwards.</p>
        <div class="actions">
          <button class="ui-btn ui-btn-primary" :disabled="creating" @click="createUser">
            <span v-if="creating" class="ui-spin"></span><template v-else>Create account</template>
          </button>
        </div>
      </section>

      <div class="ui-card tbl">
        <table>
          <thead><tr><th>Person</th><th>Role</th><th class="c">Modules</th><th class="c">Status</th><th class="c">Last signed in</th><th></th></tr></thead>
          <tbody>
            <tr v-if="!usersLoaded"><td colspan="6" class="ui-hint pad">Loading accounts…</td></tr>
            <tr v-for="u in users" :key="u.id" :class="{ off: !u.is_active }">
              <td>
                <div class="who">
                  <span class="av sm"><img v-if="u.avatar" :src="u.avatar" alt="" /><template v-else>{{ (u.full_name || '?').split(' ').map((p: string) => p[0]).slice(0, 2).join('').toUpperCase() }}</template></span>
                  <div><b>{{ u.full_name }}</b><small>{{ u.email }}{{ u.phone ? ` · ${u.phone}` : '' }}</small></div>
                </div>
              </td>
              <td>
                <div v-if="isSuper" class="ui-select-wrap tight">
                  <select class="ui-select" :value="u.role" :disabled="busyUser === u.id" @change="patchUser(u, { role: ($event.target as HTMLSelectElement).value })">
                    <option v-for="r in roles" :key="r.value" :value="r.value">{{ r.label }}</option>
                  </select>
                </div>
                <span v-else class="ui-badge">{{ u.role_label }}</span>
                <div v-if="isSuper && customRoles.length" class="ui-select-wrap tight mt4">
                  <select class="ui-select" :value="u.custom_role || ''" :disabled="busyUser === u.id" title="Custom role" @change="patchUser(u, { custom_role: ($event.target as HTMLSelectElement).value || null })">
                    <option value="">No custom role</option>
                    <option v-for="r in customRoles" :key="r.id" :value="r.id">{{ r.name }}</option>
                  </select>
                </div>
              </td>
              <td class="c"><span class="count" :title="(u.modules || []).join(', ')">{{ u.is_super_admin ? 'All' : (u.modules || []).length }}</span></td>
              <td class="c">
                <button v-if="isSuper" class="pill" :class="u.is_active ? 'on' : ''" :disabled="busyUser === u.id"
                  @click="patchUser(u, { is_active: !u.is_active })">{{ u.is_active ? 'Active' : 'Disabled' }}</button>
                <span v-else class="ui-badge" :class="u.is_active ? 'ui-badge-green' : 'ui-badge-amber'">{{ u.is_active ? 'Active' : 'Disabled' }}</span>
              </td>
              <td class="c ago">{{ u.last_login ? new Date(u.last_login).toLocaleDateString() : 'Never' }}</td>
              <td class="c">
                <button v-if="isSuper" class="ui-btn ui-btn-ghost sm" @click="resetFor = u; resetPw = ''"><i class="fa-solid fa-key"></i></button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <section class="ui-card pad croles">
        <h3 class="ui-h2">Custom roles</h3>
        <p class="ui-hint mb">Make roles that fit your school, such as <i>Accounts Clerk</i> or <i>Exams Officer</i>. A custom role starts from a base role (which sets what kind of records the person can see) and has its own list of modules. Give it to a person in the table above or when adding staff.</p>
        <div v-for="r in customRoles" :key="r.id" class="crole">
          <header @click="crOpen = crOpen === r.id ? 0 : r.id">
            <b>{{ r.name }}</b><small>based on {{ r.base_role_label }} · {{ r.modules.length }} modules · {{ r.users }} user{{ r.users === 1 ? '' : 's' }}</small>
            <i class="fa-solid" :class="crOpen === r.id ? 'fa-chevron-up' : 'fa-chevron-down'"></i>
          </header>
          <div v-if="crOpen === r.id" class="crole-body">
            <div class="grid4">
              <label class="fld"><span>Name</span><input class="ui-input" v-model="r.name" :disabled="!isSuper" /></label>
              <label class="fld"><span>Base role</span><div class="ui-select-wrap"><select class="ui-select" v-model="r.base_role" :disabled="!isSuper"><option v-for="b in baseRoles" :key="b.value" :value="b.value">{{ b.label }}</option></select></div></label>
              <label class="fld"><span>Description</span><input class="ui-input" v-model="r.description" :disabled="!isSuper" /></label>
            </div>
            <div v-for="g in groups" :key="g.name" class="mgroup">
              <small>{{ g.name }}</small>
              <div class="chips"><label v-for="m in g.modules" :key="m.key" class="chip" :class="{ on: r.modules.includes(m.key) }"><input type="checkbox" :checked="r.modules.includes(m.key)" :disabled="!isSuper" @change="crToggle(r, m.key)" />{{ m.label }}</label></div>
            </div>
            <div v-if="isSuper" class="actions">
              <button class="ui-btn ui-btn-ghost" :disabled="crBusy === r.id" @click="deleteCustomRole(r)"><i class="fa-regular fa-trash-can"></i> Delete role</button>
              <button class="ui-btn ui-btn-primary" :disabled="crBusy === r.id" @click="saveCustomRole(r)">Save role</button>
            </div>
          </div>
        </div>
        <p v-if="!customRoles.length" class="ui-hint">No custom roles yet.</p>
        <div v-if="isSuper" class="grid4 mt">
          <label class="fld"><span>New role name</span><input class="ui-input" v-model="crDraft.name" placeholder="e.g. Accounts Clerk" /></label>
          <label class="fld"><span>Based on</span><div class="ui-select-wrap"><select class="ui-select" v-model="crDraft.base_role"><option v-for="b in baseRoles" :key="b.value" :value="b.value">{{ b.label }}</option></select></div></label>
          <label class="fld"><span>Description</span><input class="ui-input" v-model="crDraft.description" placeholder="optional" /></label>
          <div class="fld end"><button class="ui-btn ui-btn-primary" :disabled="crBusy === -1" @click="createCustomRole"><i class="fa-solid fa-plus"></i> Create role</button></div>
        </div>
      </section>

      <div v-if="resetFor" class="modal" @click.self="resetFor = null">
        <div class="ui-card pad sheet">
          <h3 class="ui-h2">New password for {{ resetFor.full_name }}</h3>
          <p class="ui-hint mb">They can change it themselves once they are in. Tell them in person, not by SMS.</p>
          <label class="fld"><span>New password</span><input class="ui-input" type="password" autocomplete="new-password" v-model="resetPw" /></label>
          <div class="actions">
            <button class="ui-btn ui-btn-ghost" @click="resetFor = null">Cancel</button>
            <button class="ui-btn ui-btn-primary" :disabled="!resetPw || busyUser === resetFor.id" @click="doReset">Set password</button>
          </div>
        </div>
      </div>
    </template>

    <!-- ───────── Security ───────── -->
    <template v-else-if="tab === 'security'">
      <TotpSetup />
    </template>

    <!-- ───────── Module access ───────── -->
    <template v-else-if="tab === 'access'">
      <div v-if="!grid" class="ui-card pad"><span class="ui-spin"></span> Loading the access grid…</div>
      <div v-else class="ui-card gridwrap">
        <div class="ra-header">
          <span>Tick which modules each role may reach. The Super Administrator always has access to everything.</span>
          <RouterLink to="/help#roles" class="ra-help"><i class="fa-regular fa-circle-question"></i> Why these choices?</RouterLink>
        </div>
        <table class="access">
          <thead>
            <tr>
              <th class="mod">Module</th>
              <th v-for="r in grid.roles" :key="r.value" class="c role">
                <b>{{ r.label }}</b><small>{{ r.users }} user{{ r.users === 1 ? '' : 's' }}</small>
                <em v-if="r.locked">all</em>
              </th>
            </tr>
          </thead>
          <tbody>
            <template v-for="g in groups" :key="g.name">
              <tr class="grp"><td :colspan="1 + grid.roles.length">{{ g.name }}</td></tr>
              <tr v-for="m in g.modules" :key="m.key">
                <td class="mod">{{ m.label }}</td>
                <td v-for="r in grid.roles" :key="r.value" class="c">
                  <button class="tick" :class="{ on: r.locked || held(r, m.key), lock: r.locked }"
                    :disabled="r.locked || !isSuper" :aria-label="`${r.label} — ${m.label}`" @click="toggle(r, m.key)">
                    <i class="fa-solid" :class="(r.locked || held(r, m.key)) ? 'fa-check' : 'fa-minus'"></i>
                  </button>
                </td>
              </tr>
            </template>
          </tbody>
          <tfoot v-if="isSuper">
            <tr>
              <td class="mod"></td>
              <td v-for="r in grid.roles" :key="r.value" class="c">
                <template v-if="!r.locked">
                  <button class="ui-btn ui-btn-primary xs" :disabled="savingRole === r.value" @click="saveRole(r)">Save</button>
                  <button class="ui-btn ui-btn-ghost xs" :disabled="savingRole === r.value" @click="resetRole(r)">Default</button>
                </template>
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    </template>
  </div>
</template>

<style scoped>
.myslip { display:flex; justify-content:space-between; align-items:center; padding:6px 0; border-bottom:1px solid var(--nis-line-2); }
.tabs { display:flex; gap:4px; border-bottom:1.5px solid var(--nis-line); margin-bottom:18px; flex-wrap:wrap; }
.tabs button { height:42px; padding:0 16px; background:transparent; border:0; border-bottom:2.5px solid transparent; font-size:13.5px; font-weight:600; color:var(--nis-muted); cursor:pointer; display:inline-flex; align-items:center; gap:8px; }
.tabs button.on { color:var(--nis-brand); border-bottom-color:var(--nis-brand); }
.pad { padding:22px 24px; } .mb { margin-bottom:10px; }
.two { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:18px; align-items:start; }
@media (max-width:1000px){ .two { grid-template-columns:1fr; } }
.col { display:grid; gap:18px; }
.fld { display:block; margin-bottom:12px; } .fld span { display:block; font-size:10.5px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); font-weight:700; margin-bottom:5px; }
.actions { display:flex; gap:10px; justify-content:flex-end; margin-top:14px; }
.avatar-row { display:flex; gap:16px; align-items:center; margin:14px 0 18px; }
.av { width:64px; height:64px; border-radius:50%; display:grid; place-items:center; font-weight:800; font-size:20px; background:var(--nis-brand-soft); color:var(--nis-brand); overflow:hidden; flex-shrink:0; }
.av img { width:100%; height:100%; object-fit:cover; } .av.sm { width:34px; height:34px; font-size:12px; }
.avatar-row .sm { height:34px; padding:0 12px; font-size:12.5px; cursor:pointer; }
.chips { display:flex; flex-wrap:wrap; gap:6px; }
.chip { font-size:11.5px; font-weight:600; padding:4px 10px; border-radius:999px; background:var(--nis-surface-2); color:var(--nis-navy); border:1px solid var(--nis-line); }
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:16px; }
.link { padding:22px 24px; text-decoration:none; display:block; transition:border-color .15s, transform .15s; border:1.5px solid var(--nis-line); }
.link:hover { border-color:var(--nis-royal); transform:translateY(-2px); }
.link .ico { width:42px; height:42px; border-radius:12px; display:grid; place-items:center; background:var(--nis-brand-soft); color:var(--nis-brand); font-size:17px; margin-bottom:12px; }
.link b { display:block; font-family:var(--nis-font-display); font-size:16.5px; color:var(--nis-navy); margin-bottom:6px; }
.link p { font-size:12.5px; color:var(--nis-muted); line-height:1.55; margin-bottom:12px; }
.link small { font-size:12px; font-weight:700; color:var(--nis-brand); } .link small i { font-size:10px; margin-left:4px; }
.bar { display:flex; align-items:flex-start; gap:16px; justify-content:space-between; }
.newuser { margin-bottom:16px; } .grid4 { display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:0 14px; }
.tbl { overflow:auto; } table { width:100%; border-collapse:collapse; font-size:13.5px; }
th { text-align:left; font-size:11px; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); padding:10px; border-bottom:1px solid var(--nis-line); background:var(--nis-surface-2); white-space:nowrap; }
td { padding:9px 10px; border-bottom:1px solid var(--nis-line); vertical-align:middle; }
.c { text-align:center; } .pad { } tr.off { opacity:.55; }
.who { display:flex; align-items:center; gap:10px; } .who b { display:block; } .who small { color:var(--nis-muted); font-size:12px; }
.ui-select-wrap.tight { min-width:168px; } .ui-select-wrap.tight .ui-select { height:34px; font-size:12.5px; padding:0 30px 0 10px; width:100%; }
.count { font-weight:700; color:var(--nis-navy); } .ago { font-size:12.5px; color:var(--nis-muted); }
.pill { height:26px; padding:0 12px; border-radius:999px; border:1.5px solid var(--nis-line-2); background:#fff; font-size:11.5px; font-weight:700; color:var(--nis-muted); cursor:pointer; }
.pill.on { border-color:var(--nis-green); background:#eaf7f0; color:var(--nis-green); }
.ui-btn.sm { height:32px; padding:0 11px; } .ui-btn.xs { height:28px; padding:0 9px; font-size:11.5px; }
.modal { position:fixed; inset:0; background:rgba(11,22,64,.45); display:grid; place-items:center; z-index:60; padding:20px; }
.sheet { width:min(420px,100%); }
.gridwrap { overflow:auto; }
.access { font-size:13px; } .access .mod { min-width:220px; font-weight:600; color:var(--nis-navy); position:sticky; left:0; background:#fff; }
.access th.role { min-width:104px; } .access th.role b { display:block; font-size:12px; color:var(--nis-navy); text-transform:none; letter-spacing:0; }
.access th.role small { display:block; font-size:10.5px; font-weight:500; text-transform:none; letter-spacing:0; }
.access th.role em { display:block; font-style:normal; font-size:10px; font-weight:800; color:var(--nis-green); text-transform:uppercase; letter-spacing:.6px; }
.access tr.grp td { background:var(--nis-surface-2); font-size:10.5px; text-transform:uppercase; letter-spacing:.8px; font-weight:800; color:var(--nis-muted); padding:7px 10px; position:sticky; left:0; }
.tick { width:28px; height:28px; border-radius:8px; border:1.5px solid var(--nis-line-2); background:#fff; color:#c3cad8; cursor:pointer; display:grid; place-items:center; font-size:11px; }
.tick.on { border-color:var(--nis-green); background:#eaf7f0; color:var(--nis-green); }
.tick.lock { cursor:default; opacity:.8; } .tick:disabled { cursor:default; }
.access tfoot td { border-bottom:0; border-top:2px solid var(--nis-line-2); padding-top:12px; white-space:nowrap; }
.croles { margin-top:16px; } .mt4 { margin-top:4px; } .mt { margin-top:14px; } .mb { margin-bottom:12px; }
.crole { border:1px solid var(--nis-line); border-radius:12px; margin-bottom:8px; overflow:hidden; }
.crole header { display:flex; gap:10px; align-items:center; padding:10px 14px; cursor:pointer; background:var(--nis-surface-2); } .crole header small { flex:1; color:var(--nis-muted); font-size:12.5px; }
.crole-body { padding:12px 14px; display:flex; flex-direction:column; gap:10px; }
.mgroup small { display:block; font-size:10.5px; font-weight:800; text-transform:uppercase; letter-spacing:.6px; color:var(--nis-muted); margin-bottom:4px; }
.chips { display:flex; flex-wrap:wrap; gap:6px; } .chip { display:inline-flex; gap:6px; align-items:center; padding:4px 10px; border:1px solid var(--nis-line-2); border-radius:999px; font-size:12.5px; cursor:pointer; } .chip.on { background:var(--nis-brand-soft); border-color:var(--nis-royal); }
.fld.end { justify-content:flex-end; display:flex; flex-direction:column; }

.ra-header { display: flex; justify-content: space-between; align-items: center; padding: 14px 18px; border-bottom: 1px solid var(--nis-line); gap: 16px; flex-wrap: wrap; font-size: 12.5px; color: var(--nis-muted); }
.ra-help { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 700; color: var(--nis-royal); text-decoration: none; padding: 5px 12px; border: 1px solid var(--nis-line-2); border-radius: 999px; transition: background .15s, border-color .15s; white-space: nowrap; }
.ra-help:hover { background: #eef2fd; border-color: var(--nis-royal); }
</style>
