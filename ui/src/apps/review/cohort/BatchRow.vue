<script setup lang="ts">
// One batch in the history: its label and where it came from, then how far it
// got in plain words. The whole row opens the batch.
import { computed } from 'vue'
import PIcon from '../../../kernel/ui/PIcon.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import { formatWhen } from '../../../kernel/ui/status'
import { PHASE_WORDS, batchPhase, batchTotal } from './batchState'
import type { Batch } from './model'

const props = defineProps<{ batch: Batch; program: string; role: string }>()
const words = computed(() => PHASE_WORDS[batchPhase(props.batch)])
</script>

<template>
  <div class="batch-row pn-open-row" role="listitem">
    <div class="say">
      <RouterLink class="name pn-cover" :to="{ name: 'review-batch', params: { batchId: batch.batchId } }">{{ batch.label }}</RouterLink>
      <p class="facts">
        <span>{{ program }}</span>
        <span>{{ role }}</span>
        <span>{{ formatWhen(batch.createdAt) }}</span>
        <span class="id pn-mono">{{ batch.batchId }}</span>
      </p>
    </div>
    <div class="state">
      <PStatus :status="words.status" :label="words.label" />
      <span class="count pn-num">{{ batch.counts.completed ?? 0 }} of {{ batchTotal(batch) }} done<span v-if="batch.counts.failed" class="bad">, {{ batch.counts.failed }} failed</span></span>
    </div>
    <PIcon class="pn-chev" name="right" :size="16" />
  </div>
</template>

<style scoped>
.batch-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(180px, 32%) auto;
  align-items: start;
  gap: var(--pn-space-2) var(--pn-gutter);
  padding: var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
}

.say {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.name {
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  font-weight: 550;
  overflow-wrap: anywhere;
}

.name:hover {
  text-decoration: none;
}

.facts {
  display: flex;
  flex-wrap: wrap;
  gap: 2px var(--pn-space-3);
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.id {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.state {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-top: 3px;
  font-size: var(--pn-text-sm);
}

.count {
  color: var(--pn-text-muted);
}

.bad {
  color: var(--pn-danger);
}

.pn-chev {
  align-self: center;
}

:global([data-density='compact']) .batch-row {
  align-items: center;
}

:global([data-density='compact']) .batch-row .say {
  flex-direction: row;
  align-items: baseline;
  gap: var(--pn-space-3);
}

:global([data-density='compact']) .batch-row .state {
  flex-direction: row;
  align-items: baseline;
  gap: var(--pn-space-3);
  padding-top: 0;
}

@container (max-width: 560px) {
  .batch-row {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .state {
    grid-column: 1;
  }

  .pn-chev {
    grid-column: 2;
    grid-row: 1 / span 2;
  }
}
</style>
