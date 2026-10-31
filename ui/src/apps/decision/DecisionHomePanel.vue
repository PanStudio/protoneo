<script setup lang="ts">
// The decision app's panel on the kernel home page.
import { onMounted } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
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
        <h1 id="dec-home-h">Decisions</h1>
        <p class="pn-muted">Assessors, one advocate per option and a judge test whether a decision record's evidence supports its choice.</p>
      </div>
      <PButton size="lg" variant="primary" icon="plus" to="/decision/new">New decision</PButton>
    </div>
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

.top h1 {
  font-size: var(--pn-text-2xl);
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
