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
      <h2 id="dec-home-h">Decide</h2>
      <PButton size="sm" variant="primary" icon="plus" to="/decision/new">New decision</PButton>
    </div>
    <p class="pn-muted">Weigh a decision record: assessors, one advocate per option and a judge test whether its evidence supports its choice.</p>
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
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.top h2 {
  font-size: var(--pn-text-lg);
}

.panel > p {
  font-size: 13px;
}

.row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 0;
  border-bottom: 1px solid var(--pn-border);
  color: var(--pn-text);
  font-size: 13px;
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
