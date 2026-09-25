// Composition root. This is the only kernel module allowed to import from
// src/apps, and only the static registry; the kernel receives it by injection.
// Kernel and legacy UIs load as separate chunks because each brings its own
// global styles.
import { apps } from '../apps/apps'
import { isLegacyPath } from './paths'

if (isLegacyPath(window.location.pathname)) {
  void import('../legacy/main.js').then(({ mountLegacy }) => mountLegacy('#app'))
} else {
  void import('./boot').then(({ mountKernel }) => mountKernel('#app', apps))
}
