<script setup lang="ts">
// The decision app's panel on Home: the latest decisions and a way to start one.
import { onMounted } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { runWords } from '../../kernel/run/display'
import PStatus from '../../kernel/ui/PStatus.vue'
import { formatWhen } from '../../kernel/ui/status'
import { useDecisionStore } from './store'

const store = useDecisionStore()
onMounted(() => {
  if (store.status === 'idle') void store.load()
})
</script>

<template>
  <section class="panel" aria-labelledby="dec-home-h">
    <header class="pn-section-head">
      <div><h2 id="dec-home-h">Decisions</h2></div>
      <RouterLink to="/decision">All decisions</RouterLink>
      <PButton icon="plus" to="/decision/new">Start a decision</PButton>
    </header>
    <PEmpty v-if="store.error" title="Could not load decisions" tone="bad">{{ store.error.message }}<template #actions><PButton @click="store.load()">Reload decisions</PButton></template></PEmpty>
    <PSkeleton v-else-if="store.status === 'loading'" :lines="3" />
    <p v-else-if="!store.runs.length" class="note">No decisions yet. Start with a question and the options you want weighed; the panel argues them and you decide.</p>
    <div v-else class="pn-rows">
      <RouterLink v-for="r in store.runs.slice(0, 3)" :key="r.runId" :to="`/decision/runs/${r.runId}`" class="row">
        <span class="t">{{ r.title || r.runId }}</span>
        <PStatus :status="r.status" :label="runWords(r.status, r.error, r.stopReason).label" />
        <span class="pn-faint when">{{ formatWhen(r.createdAt) }}</span>
      </RouterLink>
    </div>
  </section>
</template>

<style scoped>
.note {
  margin-top: var(--pn-space-4);
  max-width: 52ch;
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  color: var(--pn-text-muted);
}

.panel { display: flex; flex-direction: column; }
.t { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; }
.row:hover .t { color: var(--pn-accent); }
.when { font-size: 12.5px; }
</style>
