<script setup lang="ts">
// Home (spec 09, Home): the desk you come back to. The headline says how many
// things wait on you. Two lanes follow: yours in ink, the decision to take now
// and the queue under it, and the machines' in pencil, what they are doing in
// the background. Under both, your work, one panel per served app.
import { computed, defineAsyncComponent, onMounted, watch } from 'vue'
import SetupChecklist from '../setup/SetupChecklist.vue'
import { useKernelServices } from '../services'
import { useAppsStore } from '../stores/apps'
import { useConnectionStore } from '../stores/connection'
import { useWaitingStore } from '../stores/waiting'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import HomeBench from './HomeBench.vue'
import HomeMove from './HomeMove.vue'
import { useSetupMove } from './setupMove'

const { apps: registry } = useKernelServices()
const appsStore = useAppsStore()
const waiting = useWaitingStore()
const connection = useConnectionStore()
const unread = computed(() => connection.lost || waiting.unread)

// The panels' code is fetched while the manifests are still on the wire, so
// "Your work" does not wait for one round trip and then another.
for (const app of registry) void app.home?.().catch(() => undefined)

const panels = computed(() =>
  appsStore.nav.filter((a) => a.home).map((a) => ({ name: a.name, component: defineAsyncComponent(a.home!) })),
)
const today = new Intl.DateTimeFormat(undefined, { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date())
const { known: setupRead, next: setupNext, left: stepsLeft, firstRun } = useSetupMove()
// With something waiting the count is the headline; with nothing, setup may
// still be waiting on you, so the desk holds until that is known too. The
// setup strip waits for the same reads, or it would flash its steps as undone.
// Setup open on the last visit is likely open still, and a first visit has no
// last visit to go by; then the desk waits for it even with work waiting, or
// the strip lands above your lane once it has drawn.
const SETUP_OPEN = 'protoneo.home.setupOpen'
const setupWasOpen = (() => {
  try {
    return localStorage.getItem(SETUP_OPEN) !== '0'
  } catch {
    return true
  }
})()
watch(
  () => (setupRead.value ? !!setupNext.value : null),
  (open) => {
    if (open === null) return
    try {
      localStorage.setItem(SETUP_OPEN, open ? '1' : '0')
    } catch {
      // Private mode: the desk only waits a little longer next time.
    }
  },
  { immediate: true },
)
const ready = computed(
  () => waiting.status === 'ready' && (setupRead.value || (!setupWasOpen && (waiting.count > 0 || unread.value))),
)

onMounted(() => {
  void waiting.load()
})
</script>

<template>
  <PPage title="Home">
    <template #title>
      <h1 :class="['headline', { calm: ready && !waiting.count && !setupNext && !unread }]">
        <template v-if="!ready">Home</template>
        <template v-else-if="waiting.count"><span class="n pn-num">{{ waiting.count }}</span> waiting on you</template>
        <template v-else-if="unread">{{ connection.lost ? 'Out of touch' : 'Home' }}</template>
        <template v-else-if="setupNext?.state === 'attention'">Setup needs you</template>
        <template v-else-if="setupNext && firstRun"><span class="n pn-num">{{ stepsLeft }}</span> {{ stepsLeft === 1 ? 'step' : 'steps' }} to your first run</template>
        <template v-else-if="setupNext"><span class="n pn-num">{{ stepsLeft }}</span> setup {{ stepsLeft === 1 ? 'step' : 'steps' }} left</template>
        <template v-else>Nothing waits on you</template>
      </h1>
    </template>
    <template #meta>{{ today }}</template>

    <div :class="['desk', { settled: ready }]">
      <PSkeleton v-if="!ready" class="holding" :lines="4" />
      <div id="setup-checklist" class="setup"><SetupChecklist v-if="setupRead" /></div>
      <HomeMove class="yours" :hold="!ready" />
      <HomeBench class="theirs" />

      <section class="work" aria-labelledby="work-h">
        <h2 id="work-h" class="work-h">Your work</h2>
        <PSkeleton v-if="appsStore.status === 'loading' || appsStore.status === 'idle'" :lines="6" />
        <PEmpty v-else-if="appsStore.status === 'error'" title="Could not load applications" tone="bad" icon="alert" :retry="() => appsStore.load()">
          {{ appsStore.error?.message }}
        </PEmpty>
        <PEmpty v-else-if="panels.length === 0" title="No application is enabled on this server" icon="app">
          Runs and sources are still available from the sidebar.
        </PEmpty>
        <div v-else :class="['apps', `n${Math.min(panels.length, 3)}`]">
          <div v-for="p in panels" :key="p.name" class="app"><component :is="p.component" /></div>
        </div>
      </section>
    </div>
  </PPage>
</template>

<style scoped>
.headline {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  /* Holds the line box of the big numeral, and the sentence's descent below
     it, from the first paint, so the count arriving does not push the desk
     down. A headline without the numeral sits at the foot of that box, on its
     dateline, with the air above it. */
  align-content: flex-end;
  column-gap: 0.22em;
  min-height: calc(var(--pn-text-4xl) * 0.9 + 0.1em);
  font-size: var(--pn-title-size);
  font-weight: 560;
  line-height: var(--pn-display-lead);
  letter-spacing: var(--pn-display-track);
}

/* Your count is the one big ink numeral on the desk, set like a folio. */
.headline .n {
  color: var(--pn-ink);
  font-size: var(--pn-text-4xl);
  font-weight: 460;
  font-optical-sizing: auto;
  font-variant-numeric: lining-nums proportional-nums;
  line-height: 0.9;
  letter-spacing: -0.045em;
}

.headline.calm {
  color: var(--pn-text-muted);
}

/* A twelve-column desk: your lane takes eight, the machines' four. */
.desk {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: var(--pn-rhythm) var(--pn-gutter);
  align-items: start;
}

.setup {
  grid-column: 1 / -1;
}

/* The lanes show once the desk has settled: the setup strip or your list
   arriving would otherwise push them down under the reader's eye. Until then
   one sketch floats over the desk and takes no room, so nothing moves when it
   goes. */
.desk {
  position: relative;
}

.desk > .yours,
.desk > .work,
.desk > .theirs {
  transition: opacity var(--pn-dur-2) var(--pn-ease);
}

.desk:not(.settled) > :is(.yours, .theirs, .work) {
  visibility: hidden;
  opacity: 0;
}

.holding {
  position: absolute;
  top: 0;
  left: 0;
  width: min(100%, 36rem);
}

.setup:empty {
  display: none;
}

.yours {
  grid-column: 1 / span 8;
}

/* The two lanes' heads share a baseline, so the note reads as written beside your lane. */
.yours,
.theirs {
  align-self: first baseline;
}

.theirs {
  grid-column: 9 / -1;
  position: sticky;
  top: calc(var(--pn-above, 0px) + var(--pn-space-5));
}

.work {
  grid-column: 1 / -1;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  padding-top: var(--pn-space-5);
  border-top: 1px solid var(--pn-border-strong);
}

.work-h {
  font-size: var(--pn-text-sm);
  font-weight: 650;
  color: var(--pn-text-muted);
}

/* The first app's panel takes the wider column; the others stack beside it. */
.apps {
  display: grid;
  gap: var(--pn-rhythm) calc(var(--pn-gutter) * 1.5);
  align-items: start;
}

.apps.n2,
.apps.n3 {
  grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
}

.apps.n3 .app:first-child {
  grid-row: span 2;
}

.app {
  min-width: 0;
}

@container shell-main (max-width: 1000px) {
  .yours,
  .theirs {
    grid-column: 1 / -1;
  }

  .theirs {
    position: relative;
    top: 0;
  }

  .apps.n2,
  .apps.n3 {
    grid-template-columns: minmax(0, 1fr);
  }

  .apps.n3 .app:first-child {
    grid-row: auto;
  }
}
</style>
