<script setup lang="ts">
// Settings (/settings/:section): left sub-navigation and one 880px column
// covering Readiness, Models, Endpoints, Subscriptions, Documents, Appearance
// and Storage (spec 08, section 8).
import { computed, onMounted, watch } from 'vue'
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
  <PPage title="Settings" wide>
    <template #meta>Stored under $PROTONEO_HOME on this machine. Secrets stay on the server.</template>
    <template v-if="section === 'readiness'" #primary>
      <PButton variant="primary" icon="refresh" :loading="checking" @click="reload">Check readiness</PButton>
    </template>

    <div class="layout">
      <nav class="subnav" aria-label="Settings sections">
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
          <div class="pn-section-rule">
            <h2 id="subs-h">Subscriptions</h2>
            <p class="pn-muted sub">Sign in with a provider subscription or local CLI login to route seats through cloud models.</p>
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
    </div>
  </PPage>
</template>

<style scoped>
.layout {
  display: grid;
  grid-template-columns: 200px minmax(0, 880px);
  gap: var(--pn-space-6);
  align-items: start;
}

.subnav {
  position: sticky;
  top: var(--pn-space-4);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.nav-item {
  display: flex;
  align-items: center;
  min-height: var(--pn-control-height);
  padding: 0 var(--pn-space-3);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-md);
  text-decoration: none;
}

.nav-item:hover {
  background: var(--pn-surface-muted);
  color: var(--pn-text);
  text-decoration: none;
}

.nav-item.is-active {
  background: var(--pn-surface-muted);
  color: var(--pn-text);
  font-weight: 600;
  box-shadow: inset var(--pn-rule-own) 0 0 var(--pn-own-you);
}

.column {
  min-width: 0;
  max-width: 880px;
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

.subs h2 {
  font-size: var(--pn-text-lg);
}

.sub {
  margin-top: var(--pn-space-1);
  font-size: var(--pn-text-sm);
}

.api-note {
  padding-top: var(--pn-space-3);
  font-size: var(--pn-text-sm);
}

@media (max-width: 900px) {
  .layout {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--pn-space-4);
  }

  .subnav {
    position: static;
    flex-direction: row;
    flex-wrap: wrap;
    gap: var(--pn-space-1);
    padding-bottom: var(--pn-space-2);
    border-bottom: 1px solid var(--pn-border);
  }

  .nav-item {
    min-height: var(--pn-control-height-sm);
    padding: 0 var(--pn-space-2);
    font-size: var(--pn-text-sm);
  }

  .nav-item.is-active {
    box-shadow: inset 0 -2px 0 var(--pn-own-you);
  }
}
</style>
