<script setup lang="ts">
// An address that names nothing (spec 09, honest states). It shows the address
// you asked for, makes going on your move, and lists every place there is.
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAppsStore } from '../stores/apps'
import PButton from '../ui/PButton.vue'
import PDecision from '../ui/PDecision.vue'
import PIcon from '../ui/PIcon.vue'
import PPage from '../ui/PPage.vue'
import { useCommandsStore } from './commands'
import { movedItem, nearestPlace } from './places'
import type { AppNavLink } from './registry'

const route = useRoute()
const router = useRouter()
const apps = useAppsStore()
const commands = useCommandsStore()

const groups = computed<{ key: string; label: string; links: AppNavLink[] }[]>(() => [
  { key: 'home', label: 'Start', links: [{ label: 'Home', to: '/', icon: 'home' }] },
  ...apps.nav.map((a) => ({ key: a.name, label: a.label, links: a.links.length ? [...a.links] : a.to ? [{ label: a.label, to: a.to, icon: a.icon }] : [] })),
  {
    key: 'workbench',
    label: 'Workbench',
    links: [
      { label: 'Runs', to: '/runs', icon: 'runs' },
      { label: 'Sources', to: '/sources', icon: 'source' },
      { label: 'Settings', to: '/settings', icon: 'settings' },
    ],
  },
])
const links = computed(() => groups.value.flatMap((g) => g.links))
const resolves = (to: string) => router.resolve(to).matched.at(-1)?.name !== 'not-found'
// An item under an old or misspelled place ("/batches/b1") beats the place alone.
const moved = computed(() => movedItem(route.path, links.value, resolves))
const near = computed(() => (moved.value ? null : nearestPlace(route.path, links.value)))
</script>

<template>
  <PPage title="Nothing lives at this address">
    <template #title>
      <h1 class="title"><span class="folio">404</span><span class="words">Nothing lives at this address</span></h1>
    </template>
    <template #meta>
      <span>You asked for <code class="addr">{{ route.path }}</code></span>
    </template>
    <div class="lost">
      <PDecision :title="moved ? `Did you mean this in ${moved.label}?` : near ? `Did you mean ${near.label}?` : 'Pick where to go next'">
        <template v-if="moved">Nothing you made is lost. In {{ moved.label }} this address is <code class="to">{{ moved.to }}</code></template>
        <template v-else-if="near">Nothing you made is lost. {{ near.label }} lives at <code class="to">{{ near.to }}</code></template>
        <template v-else>The link may be old, or the item was removed. Nothing you made is lost: your work is still on Home.</template>
        <template #secondary>
          <PButton icon="search" @click="commands.show()">Jump to…</PButton>
        </template>
        <template #primary>
          <PButton variant="primary" :to="moved?.to ?? near?.to ?? '/'">{{ moved ? 'Open it' : `Open ${near?.label ?? 'Home'}` }}</PButton>
        </template>
      </PDecision>

      <nav class="places" aria-label="Every place">
        <section v-for="(g, i) in groups" :key="g.key" class="group" :style="{ '--i': i }">
          <h2 class="pn-eyebrow">{{ g.label }}</h2>
          <ul>
            <li v-for="l in g.links" :key="l.to">
              <RouterLink :to="l.to" class="place">
                <PIcon :name="l.icon" :size="16" />
                <span class="name">{{ l.label }}</span>
                <span class="path">{{ l.to }}</span>
                <PIcon class="go" name="right" :size="14" />
              </RouterLink>
            </li>
          </ul>
        </section>
      </nav>
    </div>
  </PPage>
</template>

<style scoped>
.lost {
  display: grid;
  gap: var(--pn-rhythm);
  max-width: 960px;
}

/* The missing page's number is the one big ink numeral here, set like a folio
   with the title on its baseline. */
.title {
  display: flex;
  flex-wrap: wrap;
  align-items: last baseline;
  gap: 0 var(--pn-space-5);
  margin: 0;
  font-family: var(--pn-font-display);
  font-size: var(--pn-title-size);
  font-weight: 560;
  line-height: var(--pn-display-lead);
  letter-spacing: var(--pn-display-track);
}

.folio {
  color: var(--pn-ink);
  font-size: var(--pn-text-4xl);
  font-weight: 460;
  font-variant-numeric: lining-nums proportional-nums;
  line-height: 0.9;
  letter-spacing: -0.045em;
}

.to {
  font-family: var(--pn-font-mono);
  font-size: 0.92em;
}

.addr {
  font-family: var(--pn-font-mono);
  font-size: 0.95em;
  padding: 1px 6px;
  border: 1px dashed var(--pn-pencil-line);
  border-radius: var(--pn-radius-sm);
  text-decoration: line-through;
  text-decoration-color: var(--pn-text-faint);
  overflow-wrap: anywhere;
}

.places {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: var(--pn-space-6) var(--pn-space-7);
}

.group {
  animation: pn-rise var(--pn-dur-3) var(--pn-ease-out) backwards;
  animation-delay: calc(var(--i) * 50ms);
}

.group h2 {
  margin-bottom: var(--pn-space-1);
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

.place {
  display: grid;
  grid-template-columns: auto 1fr auto auto;
  align-items: center;
  gap: var(--pn-space-3);
  padding: var(--pn-space-3) var(--pn-space-1);
  border-bottom: 1px solid var(--pn-border);
  color: var(--pn-text);
  text-decoration: none;
  transition: background var(--pn-dur-1), padding var(--pn-dur-1);
}

.place:hover {
  padding-inline: var(--pn-space-3);
  background: var(--pn-surface-muted);
}

.place:focus-visible {
  outline: 2px solid var(--pn-ink);
  outline-offset: 2px;
}

.name {
  font-weight: 550;
}

.path {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.go {
  color: var(--pn-ink);
  opacity: 0;
  transform: translateX(-4px);
  transition: opacity var(--pn-dur-1), transform var(--pn-dur-1);
}

.place:hover .go,
.place:focus-visible .go {
  opacity: 1;
  transform: none;
}

@media (prefers-reduced-motion: reduce) {
  .group {
    animation: none;
  }
}
</style>
