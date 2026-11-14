<script setup lang="ts">
// Global Cmd+K / Ctrl+K command palette built on PDialog + PCombobox.
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { runWords } from '../run/display'
import { useAppsStore } from '../stores/apps'
import { useNavStore } from '../stores/nav'
import { useRunsStore } from '../stores/runs'
import { useSourcesStore } from '../stores/sources'
import { useThemeStore } from '../stores/theme'
import PCombobox, { type ComboboxOption } from '../ui/PCombobox.vue'
import PDialog from '../ui/PDialog.vue'
import { formatWhen, statusLabel } from '../ui/status'
import { useCommandsStore, type CommandEntry } from './commands'
import { navChords, useShortcutsStore } from './shortcuts'

const commands = useCommandsStore()
const shortcuts = useShortcutsStore()
const apps = useAppsStore()
const runs = useRunsStore()
const sources = useSourcesStore()
const theme = useThemeStore()
const nav = useNavStore()
const router = useRouter()
const query = ref('')

watch(
  () => commands.open,
  (isOpen) => {
    if (!isOpen) {
      query.value = ''
      return
    }
    if (runs.status === 'idle') void runs.load({})
    if (sources.status === 'idle') void sources.load()
  },
)

// A run's start to the minute, so two runs of one paper read apart.
function startedAt(iso: string | null): string {
  const when = formatWhen(iso)
  if (!iso || when.startsWith('Today')) return when
  return new Date(iso).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false })
}

const builtIns = computed<CommandEntry[]>(() => {
  const chord = new Map(navChords(apps.nav).map((c) => [c.to, c.keys]))
  const places: CommandEntry[] = [
    { id: 'nav:home', label: 'Home', group: 'Places', icon: 'home', shortcut: chord.get('/'), to: '/' },
    ...apps.nav.flatMap((a) =>
      a.links.map((l) => ({
        id: `nav:${l.to}`,
        label: l.label,
        group: 'Places',
        detail: a.label,
        icon: l.icon,
        shortcut: chord.get(l.to),
        to: l.to,
      })),
    ),
    { id: 'nav:runs', label: 'Runs', group: 'Places', icon: 'runs', shortcut: chord.get('/runs'), to: '/runs' },
    { id: 'nav:sources', label: 'Sources', group: 'Places', icon: 'source', shortcut: chord.get('/sources'), to: '/sources' },
  ]

  // Keywords are the words you would type for what a section changes.
  const settingsSections: { slug: string; title: string; keywords: string[] }[] = [
    { slug: '', title: 'Readiness', keywords: ['check', 'health', 'status', 'gateway', 'nodes'] },
    { slug: 'models', title: 'Models and seats', keywords: ['lineup', 'panel', 'seat', 'senior', 'chair'] },
    { slug: 'endpoints', title: 'Endpoints', keywords: ['server', 'url', 'test', 'local', 'lm studio', 'ollama', 'openai'] },
    { slug: 'subscriptions', title: 'Subscriptions', keywords: ['sign in', 'sign out', 'login', 'account', 'claude', 'copilot', 'cloud'] },
    { slug: 'documents', title: 'Documents', keywords: ['ocr', 'text recognition', 'figures', 'pdf'] },
    { slug: 'appearance', title: 'Appearance and density', keywords: ['theme', 'dark', 'light', 'rows', 'compact', 'roomy'] },
    { slug: 'storage', title: 'Storage', keywords: ['data folder', 'disk', 'files'] },
  ]
  const settings: CommandEntry[] = settingsSections.map((s) => ({
    id: `settings:${s.slug || 'readiness'}`,
    label: `Settings · ${s.title}`,
    group: 'Settings',
    icon: 'settings',
    keywords: s.keywords,
    shortcut: s.slug ? undefined : chord.get('/settings'),
    to: s.slug ? `/settings/${s.slug}` : '/settings',
  }))

  const actions: CommandEntry[] = [
    {
      id: 'act:theme',
      label: theme.isDark() ? 'Switch to light theme' : 'Switch to dark theme',
      group: 'Actions',
      icon: theme.isDark() ? 'sun' : 'moon',
      keywords: ['theme', 'dark', 'light', 'mode'],
      run: () => theme.toggle(),
    },
    {
      id: 'act:density',
      label: theme.density === 'compact' ? 'Use roomy rows' : 'Use dense rows',
      group: 'Actions',
      icon: 'sliders',
      keywords: ['density', 'compact', 'roomy'],
      run: () => {
        theme.density = theme.density === 'compact' ? 'comfortable' : 'compact'
      },
    },
    {
      id: 'act:rail',
      label: nav.rail ? 'Expand sidebar' : 'Collapse sidebar to rail',
      group: 'Actions',
      icon: nav.rail ? 'right' : 'left',
      keywords: ['navigation', 'menu'],
      run: () => nav.toggle(),
    },
    {
      id: 'act:shortcuts',
      label: 'Show keyboard shortcuts',
      group: 'Actions',
      icon: 'keyboard',
      shortcut: '?',
      keywords: ['keys', 'keyboard', 'help', 'hotkeys'],
      run: () => {
        shortcuts.helpOpen = true
      },
    },
  ]

  const appLabel = new Map(apps.nav.map((a) => [a.name, a.label]))
  const runEntries: CommandEntry[] = runs.items.slice(0, 20).map((r) => ({
    id: `run:${r.runId}`,
    label: r.title || r.runId,
    detail: [appLabel.get(r.app) ?? r.app, runWords(r.status, r.error, r.stopReason).label ?? statusLabel(r.status), startedAt(r.createdAt)].filter(Boolean).join(' · '),
    group: 'Runs',
    icon: 'run',
    keywords: [r.runId, r.app, r.status],
    to: `/runs/${r.runId}`,
  }))

  const sourceEntries: CommandEntry[] = sources.items.slice(0, 20).map((s) => ({
    id: `source:${s.sourceId}`,
    label: s.title || s.sourceId,
    detail: s.sourceId,
    group: 'Sources',
    icon: 'document',
    keywords: [s.sourceId],
    to: `/sources/${s.sourceId}`,
  }))

  return [...places, ...commands.resolved, ...runEntries, ...sourceEntries, ...settings, ...actions]
})

const options = computed<ComboboxOption[]>(() =>
  builtIns.value.map((e) => ({
    id: e.id,
    label: e.label,
    group: e.group,
    detail: e.detail,
    icon: e.icon,
    shortcut: e.shortcut,
    keywords: e.keywords,
  })),
)

function onSelect(picked: ComboboxOption): void {
  const entry = builtIns.value.find((e) => e.id === picked.id)
  if (!entry) return
  commands.hide()
  if (entry.to) void router.push(entry.to)
  else if (entry.run) void entry.run()
}
</script>

<template>
  <PDialog v-model:open="commands.open" title="Jump to…" width="640px" bare>
    <PCombobox
      v-model:query="query"
      :items="options"
      inline
      label="Jump to a place, record, or action"
      placeholder="Search places, records, settings, or actions…"
      empty-text="Nothing matches that search"
      @keydown.escape="commands.hide()"
      @select="onSelect"
    />
  </PDialog>
</template>
