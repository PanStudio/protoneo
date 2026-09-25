// Contract between the kernel shell and app UIs. Apps export a static registry
// (src/apps/apps.ts) of these entries; main.ts hands it to the kernel, which
// never imports app code itself.
import type { RouteRecordRaw } from 'vue-router'
import type { AppManifest } from '../api/types'

export interface AppUiEntry {
  /** Matches the server manifest `name`. */
  name: string
  navLabel: string
  /** Name from the kernel icon set (shell/icons.ts). */
  icon: string
  /** Route records with absolute paths. Components should be lazy imports. */
  routes: RouteRecordRaw[]
}

export type AppRegistry = readonly AppUiEntry[]

export interface NavApp {
  name: string
  label: string
  icon: string
  description: string
  version: string | null
  /** Router path of the app's first route, or null when the build ships no UI for it. */
  to: string | null
  /** The server lists the app and exposes a UI plugin for it. */
  served: boolean
}

function entryPath(entry: AppUiEntry | undefined): string | null {
  return entry?.routes[0]?.path ?? null
}

/**
 * Joins server manifests with the static registry. An app appears in navigation
 * only when the server serves it with a UI plugin and this build registers
 * routes for it. Server-provided labels and icons win over build defaults.
 */
export function mergeApps(manifests: readonly AppManifest[], registry: AppRegistry): NavApp[] {
  const byName = new Map(registry.map((entry) => [entry.name, entry]))
  const merged: NavApp[] = manifests.map((manifest) => {
    const entry = byName.get(manifest.name)
    byName.delete(manifest.name)
    const served = manifest.ui !== null
    return {
      name: manifest.name,
      label: manifest.ui?.nav_label ?? entry?.navLabel ?? manifest.display_name,
      icon: manifest.ui?.icon ?? entry?.icon ?? 'app',
      description: manifest.description,
      version: manifest.version,
      to: served ? entryPath(entry) : null,
      served,
    }
  })
  for (const entry of byName.values()) {
    merged.push({
      name: entry.name,
      label: entry.navLabel,
      icon: entry.icon,
      description: '',
      version: null,
      to: null,
      served: false,
    })
  }
  return merged
}
