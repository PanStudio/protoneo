// Composition root. This is the only kernel module allowed to import from
// src/apps, and only the static registry; the kernel receives it by injection.
import { apps } from '../apps/apps'
import { mountKernel } from './boot'

mountKernel('#app', apps)
