import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { useAuthStore } from './stores/auth'
import './assets/main.css'
import './lib/tours'
import { setTourUser, maybeAutoStart } from './lib/tour'
import { setupPwa } from './lib/pwa'

const app = createApp(App)
app.use(createPinia())

// Restore the session BEFORE the router runs its first navigation,
// otherwise the auth guard sees no user and bounces to /login on every reload.
const auth = useAuthStore()
auth.hydrate().finally(() => {
  setTourUser(auth.user?.id)
  router.afterEach((to) => { if (!to.meta.public) { setTourUser(useAuthStore().user?.id); maybeAutoStart(to.path) } })
  app.use(router)
  app.mount('#app')
  setupPwa()
})
