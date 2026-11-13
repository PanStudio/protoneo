<script setup lang="ts">
// How the work is shared, for someone who has never run ProtoNeo: the three
// materials drawn with the real parts (a paper's words, a machine's slip in
// pencil, the same slip once you keep it), then where the seats run, counted
// from the lineup in use. The human drives; this says so before anything runs.
import { computed } from 'vue'
import { whereOfRole, type Lineup, type Where } from '../settings/adapters'
import PIcon from '../ui/PIcon.vue'
import PProvenance, { type Where as ProvWhere } from '../ui/PProvenance.vue'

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
const seats = (n: number) => (n === 1 ? '1 seat' : `${n} seats`)
</script>

<template>
  <section class="how" aria-labelledby="how-h">
    <h2 id="how-h" class="pn-eyebrow">How the work is shared</h2>
    <ol class="three">
      <li class="m">
        <figure class="spec paper-spec" aria-hidden="true">
          <blockquote class="pn-paper quote">Across all 48 sites, the wetter plots yielded about a fifth more grain.</blockquote>
        </figure>
        <h3><span class="pn-sign pn-sign--paper" aria-hidden="true" />Paper is what you bring</h3>
        <p>Your documents, as given. Each is cut once into spans on this machine, so every answer can quote its exact words.</p>
      </li>
      <li class="m">
        <figure class="spec" aria-hidden="true">
          <div class="pn-pencil slip">
            <PProvenance who="Reader" :model="sample?.modelKey ?? null" :where="sample ? PROV[sample.where] : null" />
            <span class="line">Wetter plots gave about 20% more grain, at all 48 sites.</span>
          </div>
        </figure>
        <h3><span class="pn-sign pn-sign--pencil" aria-hidden="true" />Pencil is the machines</h3>
        <p>Seats read, draft and argue. Their work is hatched and signed: who wrote it, on which model, and where it ran. It is never final.</p>
      </li>
      <li class="m">
        <figure class="spec" aria-hidden="true">
          <div class="pn-pencil is-inked slip">
            <span class="kept"><span class="pn-sign pn-sign--ink" />Kept by you</span>
            <span class="line">Wetter plots gave about 20% more grain, at all 48 sites.</span>
          </div>
        </figure>
        <h3><span class="pn-sign pn-sign--ink" aria-hidden="true" />Ink is you</h3>
        <p>You decide what to keep, what to send, and when a piece of work is done. Pencil turns to ink only when you take it.</p>
      </li>
    </ol>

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

.three {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  grid-template-rows: auto auto auto;
  gap: var(--pn-space-2) var(--pn-space-5);
  margin: 0;
  padding: 0;
  list-style: none;
}

.m {
  display: grid;
  grid-row: span 3;
  grid-template-rows: subgrid;
  min-width: 0;
}

.spec {
  display: flex;
  align-items: stretch;
  min-height: 92px;
  margin: 0 0 var(--pn-space-2);
}

.quote {
  flex: 1;
  margin: 0;
  padding: var(--pn-space-4) var(--pn-space-4) var(--pn-space-4) var(--pn-space-5);
  border-left: 2px solid var(--pn-own-source);
  font-size: var(--pn-text-md);
  line-height: 1.45;
  text-wrap: pretty;
}

.slip {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: var(--pn-space-2);
  min-width: 0;
  padding-block: var(--pn-space-3);
  padding-right: var(--pn-space-3);
  font-size: var(--pn-text-sm);
}

.slip :deep(.pn-prov) {
  flex-wrap: wrap;
  row-gap: 2px;
}

.line {
  color: var(--pn-text);
  line-height: 1.4;
}

.kept {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-ink);
  font-size: var(--pn-text-xs);
  font-weight: 600;
}

h3 {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  margin: 0;
  font-size: var(--pn-text-md);
  font-weight: 600;
}

h3 .pn-sign--paper {
  height: 12px;
}

.m p {
  margin: 0;
  max-width: 40ch;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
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

@container shell-main (max-width: 760px) {
  .three {
    grid-template-columns: minmax(0, 1fr);
    row-gap: var(--pn-space-2);
  }

  .m + .m {
    margin-top: var(--pn-space-4);
  }

  .spec {
    min-height: 0;
  }
}
</style>
