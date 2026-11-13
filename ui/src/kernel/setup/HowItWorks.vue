<script setup lang="ts">
// How the work is shared, for someone who has never run ProtoNeo: the three
// materials drawn with the real parts (a paper's words, a machine's slip in
// pencil, the same slip once you keep it), then where the seats run, counted
// from the lineup in use. The human drives; this says so before anything runs.
import { computed } from 'vue'
import { whereOfRole, type Lineup, type Where } from '../settings/adapters'
import PIcon from '../ui/PIcon.vue'
import PMaterials from '../ui/PMaterials.vue'
import type { Where as ProvWhere } from '../ui/PProvenance.vue'

const props = defineProps<{ lineup: Lineup | null }>()

const SITES: readonly { id: Where; word: string; icon: string }[] = [
  { id: 'machine', word: 'This machine', icon: 'server' },
  { id: 'network', word: 'Local network', icon: 'network' },
  { id: 'cloud', word: 'Cloud', icon: 'cloud' },
]
const PROV: Readonly<Record<Where, ProvWhere>> = { machine: 'local', network: 'network', cloud: 'cloud' }

const roles = computed(() => (props.lineup?.roles ?? []).map((r) => ({ ...r, where: whereOfRole(r) })))
const count = (where: Where) => roles.value.filter((r) => r.where === where).length
const sites = computed(() => SITES.map((s) => ({ ...s, n: count(s.id) })).filter((s) => s.n > 0 || s.id !== 'network'))
const cloud = computed(() => count('cloud'))
// The reader seat signs the sample slip, else any seat that is not in the cloud.
const sample = computed(() => roles.value.find((r) => r.role === 'reader') ?? roles.value.find((r) => r.where !== 'cloud') ?? roles.value[0] ?? null)
const signer = computed(() => ({ who: 'Reader', model: sample.value?.modelKey ?? null, where: sample.value ? PROV[sample.value.where] : null }))
const QUOTE = 'Across all 48 sites, the wetter plots yielded about a fifth more grain.'
const DRAFT = 'Wetter plots gave about 20% more grain, at all 48 sites.'
const seats = (n: number) => (n === 1 ? '1 seat' : `${n} seats`)
</script>

<template>
  <section class="how" aria-labelledby="how-h">
    <h2 id="how-h" class="pn-eyebrow">How the work is shared</h2>
    <PMaterials :signer="signer" :quote="QUOTE" :draft="DRAFT" />

    <div v-if="roles.length" class="where">
      <p class="say">Where the seats run</p>
      <ul class="sites">
        <li v-for="s in sites" :key="s.id" :class="{ none: !s.n }"><PIcon :name="s.icon" :size="14" /><b>{{ s.word }}</b> {{ seats(s.n) }}</li>
      </ul>
      <p class="pn-faint why">
        <template v-if="cloud">A cloud seat sends what it reads to its provider. Everything else stays on your own machines.</template>
        <template v-else>Nothing you add leaves your own machines.</template>
        <RouterLink to="/settings/models">Change the seats</RouterLink>
      </p>
    </div>
  </section>
</template>

<style scoped>
.how {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
}

.where {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--pn-space-2) var(--pn-space-5);
  padding-top: var(--pn-space-4);
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.say {
  margin: 0;
  color: var(--pn-text);
  font-weight: 600;
}

.sites {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-4);
  margin: 0;
  padding: 0;
  list-style: none;
  color: var(--pn-text-muted);
}

.sites li {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.sites b {
  color: var(--pn-text);
  font-weight: 500;
}

.sites .none {
  color: var(--pn-text-faint);
}

.why {
  flex: 1 1 260px;
  margin: 0;
}

.why a {
  margin-left: var(--pn-space-2);
}
</style>
