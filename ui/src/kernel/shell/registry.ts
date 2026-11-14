// Contract between the kernel shell and app UIs. Apps export a static registry
// (src/apps/apps.ts) of these entries; main.ts hands it to the kernel, which
// never imports app code itself.
import type { Component } from 'vue'
import type { RouteRecordRaw } from 'vue-router'
import type { AppManifest } from '../api/types'
import type { CommandProvider } from './commands'

/** Count shown beside a sidebar link: items waiting for the human. Null hides it. */
export type AppNavBadge = () => Promise<number | null>

/** A place an app lists under its entry in the sidebar. Actions ("New …") live in page headers. */
export interface AppNavLink {
  label: string
  to: string
  icon: string
  badge?: AppNavBadge
}

declare module 'vue-router' {
  interface RouteMeta {
    /** A full-width working surface: the sidebar collapses to its rail. */
    workspace?: boolean
  }
}

/** One thing waiting on the human, listed in the shell's "waiting on you" list. */
export interface AppWaitingItem {
  id: string
  title: string
  /** The action it asks for, as a button label: "Confirm 10 answers". */
  action: string
  /** Why it waits, in a few words: "The writer stopped". Home sets it under the action. */
  say?: string | null
  to: string
  /** The title is the source's own words, set in the source face. */
  sourceTitle?: boolean
  /** Where it sits, in a few words: a program, a track. */
  where?: string | null
  /** ISO time it has waited since. */
  since?: string | null
}

/** Reads the items an app has waiting on the human. Runs the app owns are not listed again. */
export type AppWaitingRead = () => Promise<AppWaitingItem[]>

/** Loads the code an app's waiting list needs, asking the server nothing, and
 * hands back its read. The shell keeps the read, so every app's list and the
 * runs are asked in one beat. */
export type AppWaiting = () => Promise<AppWaitingRead>

/** Machine work an app does that is not a run, such as writing a report once the
 * panel has finished. The drive bar and Home count it with the runs at work. */
export interface AppWorkingItem {
  id: string
  /** What the machines are doing, in words: "Writing the report on …". */
  title: string
  to: string
  /** ISO time the work started, when known. */
  since?: string | null
}

export type AppWorking = () => Promise<AppWorkingItem[]>

/** Lazily loaded panel an app contributes to the kernel home page. */
export type AppHomePanel = () => Promise<Component | { default: Component }>

/** As much of a run as an app needs to find its own page for it. */
export interface AppRunRef {
  id: string
  /** The run spec's meta, where an app keeps its own ids (a job, a session). */
  meta: Readonly<Record<string, unknown>>
}

/** The app's own page for one of its runs, as a link: "Open the review". */
export interface AppRunPage {
  to: string
  label: string
}

/** Where a run's page links back to its app. Null when the app has no page for this run. */
export type AppRunPageHook = (run: AppRunRef) => AppRunPage | null

export interface AppUiEntry {
  /** Matches the server manifest `name`. */
  name: string
  navLabel: string
  /** Name from the kernel icon set (shell/icons.ts). */
  icon: string
  /** Route records with absolute paths. Components should be lazy imports. */
  routes: RouteRecordRaw[]
  /** Sidebar links under the app entry. Defaults to the first route only. */
  links?: readonly AppNavLink[]
  /** Panel shown on the kernel home page while the app is served. */
  home?: AppHomePanel
  /** How quote checks name this app's source ("Quote not in the …"). Defaults to "source". */
  sourceNoun?: string
  /** Optional command palette entries and record search provider. */
  commands?: CommandProvider
  /** What this app has waiting on the human, for the drive bar. */
  waiting?: AppWaiting
  /** What this app's machines are doing that is not a run, read with what waits. */
  working?: AppWorking
  /** The app's own page for one of its runs, linked from the run's page. */
  runPage?: AppRunPageHook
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
  links: readonly AppNavLink[]
  home: AppHomePanel | null
  sourceNoun: string | null
  waiting: AppWaiting | null
  working: AppWorking | null
  runPage: AppRunPageHook | null
}

function entryPath(entry: AppUiEntry | undefined): string | null {
  return entry?.routes[0]?.path ?? null
}

/**
 * Joins server manifests with the static registry. An app appears in navigation
 * only when the server serves it with a UI plugin and this build registers
 * routes for it. Server-provided labels and icons win over build defaults.
 * Apps keep the registry's order (the server lists them by name); apps the
 * build does not register follow.
 */
export function mergeApps(manifests: readonly AppManifest[], registry: AppRegistry): NavApp[] {
  const byName = new Map(registry.map((entry) => [entry.name, entry]))
  const rank = new Map(registry.map((entry, index) => [entry.name, index]))
  const ordered = [...manifests].sort((a, b) => (rank.get(a.name) ?? registry.length) - (rank.get(b.name) ?? registry.length))
  const merged: NavApp[] = ordered.map((manifest) => {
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
      links: served && entry ? (entry.links ?? []) : [],
      home: served && entry?.home ? entry.home : null,
      sourceNoun: entry?.sourceNoun ?? null,
      waiting: served && entry?.waiting ? entry.waiting : null,
      working: served && entry?.working ? entry.working : null,
      runPage: served && entry?.runPage ? entry.runPage : null,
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
      links: [],
      home: null,
      sourceNoun: entry.sourceNoun ?? null,
      waiting: null,
      working: null,
      runPage: null,
    })
  }
  return merged
}
