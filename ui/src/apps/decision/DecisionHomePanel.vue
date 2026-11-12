<script setup lang="ts">
// The decision app's panel on the kernel home page.
import { onMounted } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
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
    <div class="top">
      <div>
        <h2 id="dec-home-h">Decisions</h2>
      </div>
      <PButton icon="plus" to="/decision/new">Start a decision</PButton>
    </div>
    <PEmpty v-if="store.error" title="Could not load decisions" tone="bad">{{ store.error.message }}<template #actions><PButton @click="store.load()">Reload decisions</PButton></template></PEmpty>
    <PSkeleton v-else-if="store.status === 'loading'" :lines="3" />
    <PEmpty v-else-if="!store.runs.length" title="No decisions yet" icon="scale">Start with a question and the options you want to compare.</PEmpty>
    <RouterLink v-for="r in store.runs.slice(0, 3)" :key="r.runId" :to="`/decision/runs/${r.runId}`" class="row">
      <span class="t">{{ r.title || r.runId }}</span>
      <PStatus :status="r.status" />
      <span class="pn-faint">{{ formatWhen(r.createdAt) }}</span>
    </RouterLink>
  </section>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.top {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 12px;
}

.top h2 {
  font-size: var(--pn-text-lg);
}

.top p {
  margin-top: 6px;
  font-size: var(--pn-text-md);
}

.row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 0;
  border-bottom: 1px solid var(--pn-border);
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  text-decoration: none;
}

.t {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
