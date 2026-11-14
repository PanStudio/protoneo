<script setup lang="ts">
// Settings › Subscriptions: the cloud sign-ins seats can route through, each
// with who it is signed in as and which seats of the lineup use it.
import { computed } from 'vue'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import SettingsGroup from './SettingsGroup.vue'
import SettingsHead from './SettingsHead.vue'
import SubscriptionCard from './SubscriptionCard.vue'

const system = useSystemStore()
const subs = computed(() => system.subscriptions.filter((s) => !s.legacy))
const signedIn = computed(() => subs.value.filter((s) => s.loggedIn).length)
</script>

<template>
  <section class="set-panel" aria-labelledby="set-subscriptions-h">
    <SettingsHead section="subscriptions">
      <template v-if="subs.length" #meta><span><span class="pn-num">{{ signedIn }} of {{ subs.length }}</span> signed in</span></template>
      <template #actions>
        <PButton size="sm" icon="refresh" :loading="system.status === 'loading'" @click="system.recheck()">Check sign-ins again</PButton>
      </template>
    </SettingsHead>

    <PEmpty v-if="!subs.length" title="No cloud providers to sign in to" icon="cloud">
      This server offers no subscription sign-in. Seats on local models work without one.
    </PEmpty>
    <SettingsGroup
      v-else
      title="Providers"
      lede="A sign-in is yours and stays on this server. A seat only uses it when the lineup routes that seat to the provider."
    >
      <ul class="pn-rows">
        <SubscriptionCard v-for="s in subs" :key="s.provider" :sub="s" />
      </ul>
    </SettingsGroup>

    <SettingsGroup title="Models through an API key" lede="For a provider you pay by key rather than by plan.">
      <p class="note">
        Add the key to the LiteLLM gateway, then name the route in a lineup file. The key never passes through this page.
      </p>
    </SettingsGroup>
  </section>
</template>

<style scoped>
.note {
  padding: var(--pn-space-3) 0;
  border-top: 1px solid var(--pn-border);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}
</style>
