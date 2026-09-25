// Mounts the frozen v0.2 UI under /legacy/. The route table mirrors
// src/router/index.js, which cannot be imported because it builds a router with
// a root history at import time. The '/legacy/' history base keeps the legacy
// views' absolute links ('/', '/settings') and named routes working unchanged.
// Stage 6 deletes this file together with the legacy views.
import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from '../App.vue'
import Home from '../views/Home.vue'
import SessionView from '../views/SessionView.vue'
import BatchView from '../views/BatchView.vue'
import SettingsView from '../views/SettingsView.vue'

export const LEGACY_BASE = '/legacy/'

const FONTS_URL =
  'https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:ital,wght@0,300;0,400;0,500;0,600;0,700;1,400&family=IBM+Plex+Serif:ital,wght@0,400;0,500;0,600;0,700;1,400&family=Noto+Sans+SC:wght@300;400;500;700&display=swap'

const routes = [
  { path: '/', name: 'Home', component: Home },
  { path: '/session/:sessionId', name: 'Session', component: SessionView, props: true },
  {
    path: '/session/:sessionId/post-review',
    name: 'PostReview',
    redirect: to => ({ name: 'Session', params: { sessionId: to.params.sessionId }, query: to.query })
  },
  { path: '/batch/:batchId', name: 'Batch', component: BatchView, props: true },
  { path: '/settings', name: 'Settings', component: SettingsView }
]

function loadFonts() {
  const link = document.createElement('link')
  link.rel = 'stylesheet'
  link.href = FONTS_URL
  document.head.appendChild(link)
}

export function mountLegacy(selector) {
  loadFonts()
  const router = createRouter({ history: createWebHistory(LEGACY_BASE), routes })
  createApp(App).use(router).mount(selector)
}
