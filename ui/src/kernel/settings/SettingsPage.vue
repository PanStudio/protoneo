<script setup lang="ts">
// Settings (/settings/:section): one strip of sections under the title and one
// centered column, covering Readiness, Models, Endpoints, Subscriptions,
// Documents, Appearance and Storage (spec 08, section 8).
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import AppearancePanel from './AppearancePanel.vue'
import DocumentsPanel from './DocumentsPanel.vue'
import EndpointsPanel from './EndpointsPanel.vue'
import LineupPanel from './LineupPanel.vue'
import ReadinessSection from './ReadinessSection.vue'
import StoragePanel from './StoragePanel.vue'
import SubscriptionCard from './SubscriptionCard.vue'

export type SettingsSectionId =
  | 'readiness'
  | 'models'
  | 'endpoints'
  | 'subscriptions'
  | 'documents'
  | 'appearance'
  | 'storage'

const SECTIONS: { id: SettingsSectionId; label: string }[] = [
  { id: 'readiness', label: 'Readiness' },
  { id: 'models', label: 'Models' },
  { id: 'endpoints', label: 'Endpoints' },
  { id: 'subscriptions', label: 'Subscriptions' },
  { id: 'documents', label: 'Documents' },
  { id: 'appearance', label: 'Appearance' },
  { id: 'storage', label: 'Storage' },
]

const LEGACY_TABS: Readonly<Record<string, SettingsSectionId>> = {
  models: 'models',
  accounts: 'subscriptions',
  servers: 'endpoints',
  documents: 'documents',
  privacy: 'storage',
}

const VALID = new Set<string>(SECTIONS.map((s) => s.id))

const settings = useSettingsStore()
const system = useSystemStore()
const route = useRoute()
const router = useRouter()

const section = computed<SettingsSectionId>(() => {
  const param = typeof route.params.section === 'string' ? route.params.section : ''
  if (VALID.has(param)) return param as SettingsSectionId
  const legacy = typeof route.query.tab === 'string' ? LEGACY_TABS[route.query.tab] : undefined
  return legacy ?? 'readiness'
})

// On a phone the strip scrolls sideways; the current section is brought into view.
const strip = ref<HTMLElement | null>(null)
watch(
  section,
  async () => {
    await nextTick()
    strip.value?.querySelector('.is-active')?.scrollIntoView?.({ inline: 'center', block: 'nearest' })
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

const subs = computed(() => system.subscriptions.filter((s) => !s.legacy))
const ready = computed(() => settings.status === 'ready' && system.status === 'ready')
const checking = computed(() => settings.status === 'loading' || system.status === 'loading')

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
    <template #meta>Stored under $PROTONEO_HOME on this machine. Secrets stay on the server.</template>
    <template v-if="section === 'readiness'" #primary>
      <PButton variant="primary" icon="refresh" :loading="checking" @click="reload">Check readiness</PButton>
    </template>
    <template #tabs>
      <nav ref="strip" class="sections" aria-label="Settings sections">
        <RouterLink
          v-for="s in SECTIONS"
          :key="s.id"
          :to="s.id === 'readiness' ? '/settings' : `/settings/${s.id}`"
          :class="['nav-item', { 'is-active': section === s.id }]"
          :aria-current="section === s.id ? 'page' : undefined"
        >
          {{ s.label }}
        </RouterLink>
      </nav>
    </template>

    <div class="column">
      <AppearancePanel v-if="section === 'appearance'" />
      <PEmpty
        v-else-if="settings.status === 'error' || system.status === 'error'"
        title="Could not read settings"
        tone="bad"
      >
        {{ settings.error?.message ?? system.error?.message }}
        <template #actions><PButton size="sm" variant="primary" @click="reload">Retry</PButton></template>
      </PEmpty>
      <PSkeleton v-else-if="!ready && !settings.lineups.length && !system.health" :lines="8" />
      <ReadinessSection v-else-if="section === 'readiness'" />
      <LineupPanel v-else-if="section === 'models'" />
      <EndpointsPanel v-else-if="section === 'endpoints'" />
      <section v-else-if="section === 'subscriptions'" class="subs" aria-labelledby="subs-h">
        <div class="pn-section-head">
          <div>
            <h2 id="subs-h">Subscriptions</h2>
            <p>Sign in with a provider subscription or local CLI login to route seats through cloud models.</p>
          </div>
        </div>
        <PEmpty v-if="!subs.length" title="No subscription providers registered" />
        <SubscriptionCard v-for="s in subs" :key="s.provider" :sub="s" />
        <p class="pn-faint api-note">
          For API-key models, add the keys to the LiteLLM gateway and name the routes in a lineup file.
        </p>
      </section>
      <DocumentsPanel v-else-if="section === 'documents'" />
      <StoragePanel v-else-if="section === 'storage'" />
    </div>
  </PPage>
</template>

<style scoped>
/* The head, the section strip and the column share one measure. */
.settings {
  --pn-page-max: calc(1040px + 2 * var(--pn-page-pad));
}

.sections {
  display: flex;
  gap: var(--pn-space-5);
  overflow-x: auto;
  scrollbar-width: none;
}

.nav-item {
  flex: none;
  display: inline-flex;
  align-items: center;
  min-height: calc(var(--pn-control-height) + 4px);
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-sm) var(--pn-font);
  text-decoration: none;
  box-shadow: inset 0 -2px 0 transparent;
  transition: color var(--pn-dur-1) var(--pn-ease);
}

.nav-item:hover {
  color: var(--pn-text);
  text-decoration: none;
}

.nav-item.is-active {
  color: var(--pn-text);
  box-shadow: inset 0 -2px 0 var(--pn-text);
}

.column {
  min-width: 0;
  max-width: 1040px;
  padding-top: var(--pn-space-4);
}

.column :deep(.pn-mono),
.column :deep(code) {
  font-size: var(--pn-text-xs);
}

.subs {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.subs > .pn-section-head {
  margin-bottom: var(--pn-space-2);
}

.api-note {
  padding-top: var(--pn-space-3);
  font-size: var(--pn-text-sm);
}
</style>
