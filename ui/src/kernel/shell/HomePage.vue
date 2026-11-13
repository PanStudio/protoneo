<script setup lang="ts">
// Home (spec 09, Home): the desk you come back to. The headline says how many
// things wait on you. Two lanes follow: yours in ink, the decision to take now
// and the queue under it, and the machines' in pencil, what they are doing in
// the background. Under both, your work, one panel per served app.
import { computed, defineAsyncComponent, onMounted } from 'vue'
import SetupChecklist from '../setup/SetupChecklist.vue'
import { useAppsStore } from '../stores/apps'
import { useWaitingStore } from '../stores/waiting'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import HomeBench from './HomeBench.vue'
import HomeMove from './HomeMove.vue'

const appsStore = useAppsStore()
const waiting = useWaitingStore()

const panels = computed(() =>
  appsStore.nav.filter((a) => a.home).map((a) => ({ name: a.name, component: defineAsyncComponent(a.home!) })),
)
const today = new Intl.DateTimeFormat(undefined, { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date())
const ready = computed(() => waiting.status === 'ready')

onMounted(() => void waiting.load())
</script>

<template>
  <PPage title="Home">
    <template #title>
      <h1 :class="['headline', { calm: ready && !waiting.count }]">
        <template v-if="!ready">Home</template>
        <template v-else-if="waiting.count"><span class="n pn-num">{{ waiting.count }}</span> waiting on you</template>
        <template v-else>Nothing waits on you</template>
      </h1>
    </template>
    <template #meta>{{ today }}</template>

    <div class="desk">
      <div id="setup-checklist" class="setup"><SetupChecklist /></div>
      <HomeMove class="yours" />
      <HomeBench class="theirs" />

      <section class="work" aria-labelledby="work-h">
        <h2 id="work-h" class="work-h">Your work</h2>
        <PSkeleton v-if="appsStore.status === 'loading' || appsStore.status === 'idle'" :lines="6" />
        <PEmpty v-else-if="appsStore.status === 'error'" title="Could not load applications" tone="bad" icon="alert">
          {{ appsStore.error?.message }}
          <template #actions><PButton size="sm" @click="appsStore.load()">Retry</PButton></template>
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
  align-items: baseline;
  gap: 0.28em;
  font-size: var(--pn-title-size);
  font-weight: 600;
  line-height: 1.04;
  letter-spacing: -0.032em;
}

/* Your count is the one big ink numeral on the desk. */
.headline .n {
  color: var(--pn-ink);
  font-size: 1.32em;
  font-weight: 650;
  letter-spacing: -0.05em;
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

.setup:empty {
  display: none;
}

.yours {
  grid-column: 1 / span 8;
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
