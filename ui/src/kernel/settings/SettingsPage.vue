<script setup lang="ts">
// Settings (/settings/:section): the machines you drive, configured. A sticky
// list of sections on the left says how each one stands; the section on the
// right opens with what it controls for you, then its ruled groups. Under
// 900px of sheet the list becomes one line that scrolls sideways.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import { useThemeStore } from '../stores/theme'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import AppearancePanel from './AppearancePanel.vue'
import DocumentsPanel from './DocumentsPanel.vue'
import EndpointsPanel from './EndpointsPanel.vue'
import LineupPanel from './LineupPanel.vue'
import ReadinessSection from './ReadinessSection.vue'
import SettingsHead from './SettingsHead.vue'
import StoragePanel from './StoragePanel.vue'
import SubscriptionsPanel from './SubscriptionsPanel.vue'
import { signInsWanted } from './adapters'
import { LEGACY_TABS, SECTIONS, sectionPath, type SettingsSectionId } from './sections'

export type { SettingsSectionId } from './sections'

type Tone = 'ok' | 'warn' | 'bad' | 'muted'

const VALID = new Set<string>(SECTIONS.map((s) => s.id))

const settings = useSettingsStore()
const system = useSystemStore()
const theme = useThemeStore()
const route = useRoute()
const router = useRouter()

const section = computed<SettingsSectionId>(() => {
  const param = typeof route.params.section === 'string' ? route.params.section : ''
  if (VALID.has(param)) return param as SettingsSectionId
  const legacy = typeof route.query.tab === 'string' ? LEGACY_TABS[route.query.tab] : undefined
  return legacy ?? 'readiness'
})

// On a narrow sheet the list scrolls sideways; the current section is brought into view.
// In the next frame, with the page's own layout: asked mid-mount, it lays the page out
// before the settings are even sent for.
const nav = ref<HTMLElement | null>(null)
watch(
  section,
  () => {
    requestAnimationFrame(() => nav.value?.querySelector('[aria-current="page"]')?.scrollIntoView?.({ inline: 'center', block: 'nearest' }))
  },
  { immediate: true, flush: 'post' },
)

// Normalize legacy ?tab= links onto /settings/:section.
watch(
  () => route.query.tab,
  (legacy) => {
    if (typeof legacy === 'string' && LEGACY_TABS[legacy]) {
      void router.replace({ name: 'settings', params: { section: LEGACY_TABS[legacy] } })
    }
  },
  { immediate: true },
)

const ready = computed(() => settings.status === 'ready' && system.status === 'ready')
const known = computed(() => system.status === 'ready' || !!system.health)
const failure = computed(() => settings.error ?? system.error)

// One short line of state under each section's name, so the list doubles as a summary.
const hints = computed<Record<SettingsSectionId, { text: string; tone: Tone }>>(() => {
  const g = system.health?.gateway.state ?? 'unknown'
  const subs = system.subscriptions.filter((s) => !s.legacy)
  const signedIn = subs.filter((s) => s.loggedIn).length
  const eps = [...settings.endpoints().localhost, ...settings.endpoints().lan]
  const on = eps.filter((e) => e.enabled).length
  const pdf = settings.pdfOptions()
  const lineup = system.lineup
  const wanted = signInsWanted(lineup?.roles.map((r) => r.route) ?? [], system.subscriptions)
  const waits = wanted.reduce((n, w) => n + w.seats, 0)
  const [firstWanted] = wanted
  // A list not read yet, or not readable, claims nothing: "None" would be a guess.
  const unread = { text: failure.value ? 'Unread' : 'Reading', tone: 'muted' } as const
  const sysRead = system.status === 'ready'
  const setRead = settings.status === 'ready'
  return {
    readiness: !known.value
      ? { text: failure.value ? 'Unread' : 'Not checked yet', tone: 'muted' }
      : g === 'unreachable'
        ? { text: 'Gateway not answering', tone: 'bad' }
        : g === 'degraded'
          ? { text: 'Gateway degraded', tone: 'warn' }
          : !lineup
            ? { text: 'No lineup in use', tone: 'warn' }
            : waits
              ? { text: `${waits} ${waits === 1 ? 'seat waits' : 'seats wait'} on a sign-in`, tone: 'warn' }
              : { text: 'Everything answers', tone: 'ok' },
    models: lineup ? { text: `${lineup.name} · ${lineup.roles.length} seats`, tone: 'muted' } : known.value ? { text: 'No lineup', tone: 'warn' } : unread,
    endpoints: !setRead ? unread : { text: eps.length ? `${eps.length} ${eps.length === 1 ? 'server' : 'servers'} · ${on} on` : 'None yet', tone: 'muted' },
    subscriptions: firstWanted
      ? { text: wanted.length === 1 ? `${firstWanted.name.replace(/\s+subscription\b/i, '')} needed` : `${wanted.length} sign-ins needed`, tone: 'warn' }
      : !sysRead && !signedIn ? unread : { text: signedIn ? `${signedIn} signed in` : 'None signed in', tone: 'muted' },
    documents: !setRead ? unread : { text: pdf.do_ocr ? 'Text recognition on' : 'Text recognition off', tone: 'muted' },
    appearance: {
      text: `${theme.choice === 'system' ? 'System' : theme.choice === 'dark' ? 'Dark' : 'Light'} · ${theme.density === 'compact' ? 'Dense' : 'Roomy'}${theme.size === 'default' ? '' : theme.size === 'large' ? ' · Large' : ' · Small'}`,
      tone: 'muted',
    },
    storage: { text: 'This machine', tone: 'muted' },
  }
})

function reload(): void {
  void settings.load()
  void system.load()
}

onMounted(() => {
  if (settings.status === 'idle') void settings.load()
  if (system.status === 'idle' || !system.checkedAt) void system.load()
})
</script>

<template>
  <PPage title="Settings" class="settings">
    <template #meta><span>Kept in your data folder on this machine. Keys stay with the server.</span></template>

    <div class="frame">
      <nav ref="nav" class="nav" aria-label="Settings sections">
        <ol>
          <li v-for="s in SECTIONS" :key="s.id">
            <RouterLink :to="sectionPath(s.id)" class="item" :aria-current="section === s.id ? 'page' : undefined">
              <span class="label">{{ s.label }}</span>
              <span :class="['hint', `tone-${hints[s.id].tone}`]"><span class="dot" aria-hidden="true" />{{ hints[s.id].text }}</span>
            </RouterLink>
          </li>
        </ol>
      </nav>

      <!-- Each panel is its own labelled section; the error and loading states carry the heading. -->
      <div class="body">
        <AppearancePanel v-if="section === 'appearance'" />
        <template v-else-if="settings.status === 'error' || system.status === 'error'">
          <SettingsHead :section="section" />
          <PEmpty title="Could not read the settings" tone="bad" :retry="reload">
            {{ failure?.detail ?? failure?.message }}
          </PEmpty>
        </template>
        <template v-else-if="!ready && !settings.lineups.length && !system.health">
          <SettingsHead :section="section" />
          <PSkeleton :lines="8" />
        </template>
        <ReadinessSection v-else-if="section === 'readiness'" />
        <LineupPanel v-else-if="section === 'models'" />
        <EndpointsPanel v-else-if="section === 'endpoints'" />
        <SubscriptionsPanel v-else-if="section === 'subscriptions'" />
        <DocumentsPanel v-else-if="section === 'documents'" />
        <StoragePanel v-else-if="section === 'storage'" />
      </div>
    </div>
  </PPage>
</template>

<style scoped>
/* The head, the list and the section share one measure. */
.settings {
  --pn-page-max: calc(1150px + 2 * var(--pn-page-pad));
}

.frame {
  display: grid;
  grid-template-columns: 216px minmax(0, 1fr);
  gap: var(--pn-space-7);
  align-items: start;
}

.nav {
  position: sticky;
  top: calc(var(--pn-above, 0px) + var(--pn-space-5));
}

.nav ol {
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 0;
  list-style: none;
  border-left: 1px solid var(--pn-border);
}

.item {
  display: flex;
  flex-direction: column;
  gap: 1px;
  margin-left: -1px;
  padding: var(--pn-space-2) var(--pn-space-4);
  border-left: 2px solid transparent;
  color: var(--pn-text-muted);
  text-decoration: none;
  transition:
    color var(--pn-dur-1) var(--pn-ease),
    border-color var(--pn-dur-1) var(--pn-ease);
}

.item:hover {
  color: var(--pn-text);
  text-decoration: none;
}

.item[aria-current='page'] {
  border-left-color: var(--pn-ink);
  color: var(--pn-text);
}

.label {
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.item[aria-current='page'] .label {
  font-weight: 600;
}

.hint {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.dot {
  flex: none;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--pn-border-strong);
}

.tone-ok .dot {
  background: var(--pn-ok);
}

.tone-warn .dot {
  background: var(--pn-warn);
}

.tone-bad .dot {
  background: var(--pn-danger);
}

.tone-bad {
  color: var(--pn-danger);
}

.body {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-7);
  min-width: 0;
  max-width: 880px;
}

.body :deep(.set-panel) {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-7);
  min-width: 0;
}

.body :deep(.pn-mono),
.body :deep(code) {
  font-size: var(--pn-text-xs);
}

/* Narrow: the list becomes one line of sections that scrolls sideways. */
@container shell-main (max-width: 900px) {
  .frame {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--pn-space-5);
  }

  .nav {
    position: static;
    margin-inline: calc(-1 * var(--pn-page-pad));
    padding-inline: var(--pn-page-pad);
    overflow-x: auto;
    scrollbar-width: none;
    border-bottom: 1px solid var(--pn-border);
    /* Sections cut at the edge fade into the margin, which says the line
       scrolls; the fade is the page padding wide, so nothing at rest dims.
       The second layer keeps the rule underneath whole. */
    mask:
      linear-gradient(to right, transparent, #000 var(--pn-page-pad), #000 calc(100% - var(--pn-page-pad)), transparent),
      linear-gradient(#000 0 0) bottom / 100% 1px no-repeat;
  }

  .nav ol {
    flex-direction: row;
    gap: var(--pn-space-5);
    border-left: 0;
  }

  .item {
    margin: 0;
    padding: var(--pn-space-2) 0;
    border-left: 0;
    border-bottom: 2px solid transparent;
    white-space: nowrap;
  }

  .item[aria-current='page'] {
    border-bottom-color: var(--pn-ink);
  }

  .hint {
    display: none;
  }
}
</style>
