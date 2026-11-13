<script setup lang="ts">
// One run in the history: its title, what happened in people words, and the
// facts after it on one quiet line. The whole row opens the run.
import { computed } from 'vue'
import PIcon from '../ui/PIcon.vue'
import PStatus from '../ui/PStatus.vue'
import { formatDuration, formatTokens, formatWhen } from '../ui/status'
import type { RunInfo } from './adapters'
import { runWords, stopReasonText } from './display'

const props = defineProps<{ run: RunInfo; app: string }>()
const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : null)
const words = computed(() => runWords(props.run.status, props.run.error, props.run.stopReason))
const note = computed(() => {
  if (props.run.status !== 'completed' || !props.run.stopReason) return ''
  return stopReasonText(props.run.stopReason).replace(/^Completed\.\s*/, '').trim()
})
const facts = computed(() =>
  [props.app, formatWhen(props.run.createdAt), formatDuration(num(props.run.usage.wall_seconds)), formatTokens(num(props.run.usage.total_tokens)) && `${formatTokens(num(props.run.usage.total_tokens))} tokens`].filter(Boolean),
)
</script>

<template>
  <li :class="['pn-open-row', 'run-row', `is-${run.status}`]">
    <div class="say">
      <RouterLink class="name pn-source-title pn-cover" :to="{ name: 'run', params: { runId: run.runId } }">{{ run.title || run.runId }}</RouterLink>
      <p class="facts">
        <span v-for="f in facts" :key="f">{{ f }}</span>
        <span class="pn-mono id">{{ run.runId }}</span>
      </p>
    </div>
    <div class="state">
      <PStatus :status="run.status" :label="words.label" />
      <span v-if="words.sentence || note" class="why">{{ words.sentence ?? note }}</span>
      <span v-if="words.detail" class="pn-mono code" :title="words.detail">{{ words.detail }}</span>
    </div>
    <slot />
    <PIcon class="pn-chev" name="right" :size="16" />
  </li>
</template>

<style scoped>
.run-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(180px, 32%) auto auto;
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
  min-width: 0;
  padding-top: 3px;
  font-size: var(--pn-text-sm);
}

.why {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.45;
}

.code {
  overflow: hidden;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pn-chev {
  align-self: center;
}

/* Compact: one line a run. The title keeps its line; facts and state follow it. */
:global([data-density='compact']) .run-row {
  align-items: center;
  padding-block: var(--pn-row-y);
}

:global([data-density='compact']) .run-row .name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  overflow-wrap: normal;
}

:global([data-density='compact']) .run-row .say {
  flex-direction: row;
  align-items: baseline;
  gap: var(--pn-space-3);
}

:global([data-density='compact']) .run-row .facts {
  flex-wrap: nowrap;
  white-space: nowrap;
}

:global([data-density='compact']) .run-row :is(.why, .code, .id) {
  display: none;
}

@container shell-main (max-width: 700px) {
  .run-row {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .state {
    grid-column: 1;
    padding-top: 0;
  }

  .pn-chev {
    display: none;
  }

  :global([data-density='compact']) .run-row .say {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
