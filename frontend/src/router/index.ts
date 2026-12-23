import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  // Scroll to the top on normal navigation; jump to #anchor when one is in
  // the URL (with enough top offset for the sticky hero on the Privacy page);
  // restore scroll position on Back / Forward.
  scrollBehavior(to, _from, savedPosition) {
    if (savedPosition) return savedPosition
    if (to.hash) {
      return new Promise(resolve => {
        setTimeout(() => resolve({ el: to.hash, top: 90, behavior: 'smooth' }), 50)
      })
    }
    return { top: 0 }
  },
  routes: [
    // PUBLIC
    { path: '/',        name: 'public_home', component: () => import('@/views/PublicHomeView.vue'), meta: { public: true, title: 'NISDAS — Home' } },
    { path: '/privacy', name: 'privacy',     component: () => import('@/views/PrivacyView.vue'),    meta: { public: true, title: 'Privacy notice · NISDAS' } },
    { path: '/terms',   name: 'terms',       component: () => import('@/views/TermsView.vue'),      meta: { public: true, title: 'Terms of service · NISDAS' } },
    { path: '/signin', name: 'signin', redirect: { path: '/' }, meta: { public: true } },
    { path: '/forgot-password', name: 'forgot_password', component: () => import('@/views/ForgotPasswordView.vue'), meta: { public: true, title: 'Forgot password · NISDAS' } },
    { path: '/reset-password',  name: 'reset_password',  component: () => import('@/views/ResetPasswordView.vue'),  meta: { public: true, title: 'Reset password · NISDAS' } },
    { path: '/apply', name: 'apply',       redirect: { path: '/' }, meta: { public: true } },
    { path: '/help',  name: 'help',        component: () => import('@/views/HelpView.vue'),       meta: { title: 'Help · NISDAS' } },
    { path: '/announcements', name: 'announcements', component: () => import('@/views/AnnouncementsView.vue'), meta: { public: true, title: 'Announcements · NISDAS' } },
    { path: '/announcements/:id', name: 'announcement_detail', component: () => import('@/views/AnnouncementDetailView.vue'), meta: { public: true, title: 'Announcement · NISDAS' } },
    { path: '/apply/status', name: 'apply_status', component: () => import('@/views/ApplyStatusView.vue'), meta: { public: true, title: 'Track your application · NISDAS' } },
    { path: '/login', name: 'login',       redirect: (to) => ({ name: 'signin', query: to.query.next ? { next: to.query.next } : {} }) },

    // AUTHENTICATED (admin app, under AppShell)
    {
      path: '/',
      component: () => import('@/components/layout/AppShell.vue'),
      meta: { requiresAuth: true },
      children: [
        { path: 'dashboard',  name: 'dashboard',  component: () => import('@/views/DashboardView.vue'), meta: { module: 'dashboard', noScroll: true } },
        { path: 'portal',     name: 'portal',     component: () => import('@/views/PortalView.vue'), meta: { module: 'portal', title: 'Family portal · NISDAS'  } },
        { path: 'home',       name: 'home',       component: () => import('@/views/HomeAppsView.vue'), meta: { noScroll: true, title: 'School apps · NISDAS' } },
        { path: 'students',   name: 'students',   component: () => import('@/views/StudentsView.vue'), meta: { module: 'students' } },
        { path: 'billing',    name: 'billing',    component: () => import('@/views/BillingView.vue'), meta: { module: 'billing' } },
        { path: 'accounts',   name: 'accounts',   component: () => import('@/views/AccountsView.vue'), meta: { module: 'finance', title: 'Accounts · NISDAS' } },
        { path: 'operations', name: 'operations', component: () => import('@/views/OperationsView.vue'), meta: { module: 'operations', title: 'School operations · NISDAS'  } },
        { path: 'reports',    name: 'reports',    component: () => import('@/views/ReportsView.vue'), meta: { module: 'reports', title: 'Reports & exports · NISDAS'  } },
        { path: 'reports/view/:kind', name: 'report_preview', component: () => import('@/views/ReportPreviewView.vue'), meta: { module: 'reports', title: 'Report preview · NISDAS' } },
        { path: 'audit',      name: 'audit',      component: () => import('@/views/AuditView.vue'), meta: { module: 'audit', title: 'Audit trail · NISDAS'  } },
        { path: 'import',     name: 'import',     component: () => import('@/views/ImportView.vue'), meta: { module: 'import', title: 'Bulk import · NISDAS'  } },
        { path: 'integrations', name: 'integrations', component: () => import('@/views/IntegrationsView.vue'), meta: { module: 'integrations', title: 'Integrations · NISDAS'  } },
        { path: 'exams',      name: 'exams',      component: () => import('@/views/ExamsView.vue'), meta: { module: 'exams' } },
        { path: 'timetable',  name: 'timetable',  component: () => import('@/views/TimetableView.vue'), meta: { module: 'timetable' } },
        { path: 'attendance', name: 'attendance', component: () => import('@/views/AttendanceView.vue'), meta: { module: 'attendance' } },
        { path: 'homework',   name: 'homework',   component: () => import('@/views/HomeworkView.vue'), meta: { module: 'homework' } },
        { path: 'news',       name: 'news',       component: () => import('@/views/NewsView.vue'), meta: { module: 'news' } },
        { path: 'calendar',   name: 'calendar',   component: () => import('@/views/CalendarView.vue'), meta: { module: 'calendar' } },
        { path: 'messaging',  name: 'messaging',  component: () => import('@/views/MessagingView.vue'), meta: { module: 'messaging' } },
        { path: 'analytics',  name: 'analytics',  component: () => import('@/views/AnalyticsView.vue'), meta: { module: 'analytics', noScroll: true } },
        { path: 'results',    name: 'results',    component: () => import('@/views/ResultsView.vue'), meta: { module: 'results' } },
        { path: 'enquiries',  name: 'enquiries',  component: () => import('@/views/EnquiriesView.vue'), meta: { module: 'enquiries' } },
        { path: 'hr',         name: 'hr',         component: () => import('@/views/HRView.vue'), meta: { module: 'hr' } },
        { path: 'ai',          name: 'ai',          component: () => import('@/views/AIHubView.vue'), meta: { title: 'SIONAI · NISDAS' } },
        { path: 'ai/chat',     name: 'ai_chat',     component: () => import('@/views/AIView.vue'), meta: { module: 'ai', noScroll: true, title: 'Chat with SIONAI · NISDAS' } },
        { path: 'ai/preferences', name: 'ai_preferences', component: () => import('@/views/AIPreferencesView.vue'), meta: { title: 'SIONAI preferences · NISDAS' } },
        { path: 'ai/analytics', name: 'ai_analytics', component: () => import('@/views/AILessonAnalyticsView.vue'), meta: { module: 'ai', title: 'Lesson Notes Analytics · NISDAS' } },
        { path: 'profile',    name: 'profile',    component: () => import('@/views/ProfileView.vue'), meta: { title: 'User profile · NISDAS' } },
        { path: 'settings',   name: 'settings',   component: () => import('@/views/SettingsView.vue'), meta: { module: 'settings' } },
      ],
    },
  ],
})

router.beforeEach((to) => {
  // Overview tabs were consolidated on the Dashboard — redirect the old links.
  if (to.name === 'billing' && to.query.tab === 'overview') {
    return { name: 'dashboard', query: {} }
  }
  if (to.name === 'accounts' && to.query.tab === 'dashboard') {
    return { name: 'dashboard', query: {} }
  }
  const auth = useAuthStore()
  const isFamily = ['parent', 'student'].includes(auth.user?.role || '')
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return { name: 'login', query: { next: to.fullPath } }
  }
  if (to.name === 'login' && auth.isAuthenticated) {
    if (isFamily) return { name: 'portal' }
    return auth.can('analytics') ? { name: 'analytics', query: { tab: 'overview' } } : { name: 'dashboard' }
  }
  // The Intelligent dashboard is the main Dashboard for everyone who has the
  // Analytics module; others (teachers, custom roles without it) keep the
  // classic dashboard page.
  if (to.name === 'dashboard' && auth.user && !isFamily && auth.can('analytics')) {
    return { name: 'analytics', query: { tab: 'overview' } }
  }
  // Module access. The grants come from the server on /auth/me/, so the
  // router and the API agree; this only saves a pointless round trip.
  if (to.meta.requiresAuth && auth.user) {
    const mod = to.meta.module as string | undefined
    if (mod && !auth.can(mod)) {
      return { name: isFamily ? 'portal' : (auth.can('dashboard') ? 'dashboard' : 'profile') }
    }
  }
})

router.afterEach((to) => {
  const t = to.meta?.title as string | undefined
  document.title = t || (to.name ? `${String(to.name).charAt(0).toUpperCase()}${String(to.name).slice(1)} · NISDAS SMS` : 'NISDAS SMS')
})

export default router
