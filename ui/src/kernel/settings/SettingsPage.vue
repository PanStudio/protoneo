<script setup lang="ts">
// Settings with a consumer in this version (rule 15): lineups and the model
// gateway, subscription sign-in, model servers for discovery, figure
// description, and the privacy facts the engine enforces.
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PTabs from '../ui/PTabs.vue'
import EndpointsPanel from './EndpointsPanel.vue'
import LineupPanel from './LineupPanel.vue'
import SubscriptionCard from './SubscriptionCard.vue'
import VisionPanel from './VisionPanel.vue'

const settings = useSettingsStore()
const system = useSystemStore()
const route = useRoute()
const router = useRouter()
const tab = computed({
  get: () => (typeof route.query.tab === 'string' ? route.query.tab : 'models'),
  set: (t: string) => void router.replace({ query: { tab: t } }),
})
const subs = computed(() => system.subscriptions.filter((s) => !s.legacy))
const ready = computed(() => settings.status === 'ready' && system.status === 'ready')

function reload(): void {
  void settings.load()
  void system.load()
}

onMounted(reload)
</script>

<template>
  <PPage title="Settings">
    <template #meta>Stored under $PROTONEO_HOME on this machine. Secrets are never sent back to the browser.</template>
    <template #tabs>
      <PTabs
        v-model="tab"
        label="Settings sections"
        :tabs="[
          { id: 'models', label: 'Models and lineups' },
          { id: 'accounts', label: 'Accounts' },
          { id: 'servers', label: 'Model servers' },
          { id: 'documents', label: 'Documents' },
          { id: 'privacy', label: 'Privacy' },
        ]"
      />
    </template>
    <PEmpty v-if="settings.status === 'error' || system.status === 'error'" title="Could not read the settings" tone="bad" icon="alert">
      {{ settings.error?.message ?? system.error?.message }}
      <template #actions><PButton size="sm" @click="reload">Retry</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="!ready" :lines="8" />
    <div v-else class="body">
      <LineupPanel v-if="tab === 'models'" />
      <section v-else-if="tab === 'accounts'" class="sec">
        <SubscriptionCard v-for="s in subs" :key="s.provider" :sub="s" />
        <article class="note">
          <b>Claude and other API models</b>
          <p class="pn-muted">
            Add their API keys to the LiteLLM gateway and name the routes in a lineup. Anthropic does not permit Claude subscription sign-in from other applications, so ProtoNeo does not offer it.
          </p>
        </article>
      </section>
      <EndpointsPanel v-else-if="tab === 'servers'" />
      <section v-else-if="tab === 'documents'" class="sec">
        <h2>Figure description</h2>
        <VisionPanel />
      </section>
      <section v-else-if="tab === 'privacy'" class="sec facts">
        <p><b>Where data lives.</b> Sources, runs, ledgers and reports are stored in a SQLite database and an artifact store under $PROTONEO_HOME. Nothing is sent anywhere except to the model routes a lineup names.</p>
        <p><b>Confidential programs.</b> A run from a confidential program is refused at launch if any panelist is on a cloud model or has a network tool. The engine enforces this, not only this page.</p>
        <p><b>Venue policy.</b> Venue programs used by a reviewer, or on cloud models, require an acknowledgment that is stored with the review and printed in its report.</p>
        <p><b>Access.</b> The server listens on this machine only unless started with --allow-remote, and every request needs the startup token or its session cookie.</p>
      </section>
    </div>
  </PPage>
</template>

<style scoped>
.body {
  padding-top: 16px;
  max-width: var(--pn-page-max);
}

.sec {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

h2 {
  font-size: var(--pn-text-lg);
}

.note {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 0;
  font-size: var(--pn-text-sm);
}

.facts p {
  max-width: var(--pn-reading-measure);
  line-height: 1.6;
}
</style>
