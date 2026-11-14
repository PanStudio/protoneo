<script setup lang="ts">
// One line of the runs ledger: the run and where it ran, its state, then the
// facts in aligned columns. A glance at the row says why it ended. The whole
// row opens the run. Columns come from the list (RunsPage .history, a subgrid).
import { computed } from 'vue'
import PIcon from '../ui/PIcon.vue'
import PStatus from '../ui/PStatus.vue'
import { formatDuration, formatTokens, formatWhen } from '../ui/status'
import type { RunInfo } from './adapters'
import { elapsedSeconds, runWords, stopReasonText } from './display'

const props = defineProps<{ run: RunInfo; app: string }>()
const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : null)
const ran = computed(() => formatDuration(elapsedSeconds(props.run)))
const words = computed(() => runWords(props.run.status, props.run.error, props.run.stopReason))
const note = computed(() => {
  if (props.run.status !== 'completed' || !props.run.stopReason) return ''
  return stopReasonText(props.run.stopReason).replace(/^Completed\.\s*/, '').trim()
})
const glance = computed(() => words.value.sentence ?? (note.value || words.value.detail || ''))
</script>

<template>
  <li :class="['pn-open-row', 'run-row', `is-${run.status}`]" :title="words.detail || undefined">
    <div class="say">
      <RouterLink class="name pn-source-title pn-cover" :to="{ name: 'run', params: { runId: run.runId } }">{{ run.title || run.runId }}</RouterLink>
      <p class="sub">
        <span class="where">{{ app }} · <span class="pn-mono id">{{ run.runId }}</span></span>
        <span v-if="glance" class="glance">{{ glance }}</span>
      </p>
    </div>
    <div class="state"><PStatus :status="run.status" :label="words.label" /></div>
    <span class="c when"><span class="pn-sr-only">Started </span>{{ formatWhen(run.createdAt) }}</span>
    <span class="c n"><span v-if="ran" class="pn-sr-only">Ran for </span>{{ ran }}</span>
    <span class="c n"><span v-if="formatTokens(num(run.usage.total_tokens))" class="pn-sr-only">Tokens </span>{{ formatTokens(num(run.usage.total_tokens)) }}</span>
    <span class="end"><slot /><PIcon class="pn-chev" name="right" :size="16" /></span>
  </li>
</template>

<style scoped>
/* A ledger line: tight, every column on the title's first baseline. */
.run-row {
  display: grid;
  grid-column: 1 / -1;
  grid-template-columns: subgrid;
  align-items: baseline;
  padding: calc(var(--pn-row-y) * 0.72) 0;
  border-bottom: 1px solid var(--pn-border);
}

.say {
  min-width: 0;
}

.name {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  color: var(--pn-text);
  font-size: min(var(--pn-row-title), calc(var(--pn-text-md) * 1.14));
  line-height: 1.24;
  letter-spacing: -0.004em;
  overflow-wrap: anywhere;
  text-wrap: pretty;
}

.name:hover {
  text-decoration: none;
  color: var(--pn-ink);
}

/* Where it ran, and on a glance why it ended: two lines in one place. */
.sub {
  display: grid;
  margin: 5px 0 0;
  font-size: 12.5px;
  line-height: 1.35;
  color: var(--pn-text-muted);
}

.where,
.glance {
  grid-area: 1 / 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  transition: opacity var(--pn-dur-2) var(--pn-ease), transform var(--pn-dur-2) var(--pn-ease-out);
}

.id {
  color: var(--pn-text-faint);
  font-size: 12px;
}

.glance {
  opacity: 0;
  transform: translateY(4px);
}

.is-failed .glance,
.is-interrupted .glance {
  color: var(--pn-danger);
}

/* Where it ran gives way only to a glance; a run with nothing to say keeps it. */
.run-row:is(:hover, :focus-within) .where:not(:only-child) {
  opacity: 0;
  transform: translateY(-4px);
}

.run-row:is(:hover, :focus-within) .glance {
  opacity: 1;
  transform: none;
}

@media (hover: none) {
  .glance {
    grid-area: 2 / 1;
    margin-top: 2px;
    opacity: 1;
    transform: none;
  }

  .run-row:is(:hover, :focus-within) .where {
    opacity: 1;
    transform: none;
  }
}

.state {
  min-width: 0;
}

/* A stop reason wraps, balanced, rather than losing its last words; the dot keeps the first line. */
.state :deep(.pn-status) {
  max-width: 100%;
  align-items: baseline;
  white-space: normal;
}

.state :deep(.pn-status .text) {
  text-wrap: balance;
}

.c {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
  white-space: nowrap;
}

.n {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.end {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--pn-space-2);
  align-self: center;
}

/* Compact: one line a run. */
:global([data-density='compact']) .run-row .name {
  -webkit-line-clamp: 1;
  line-clamp: 1;
}

:global([data-density='compact']) .run-row .sub {
  display: none;
}

/* A narrow sheet: the title on its own line, then state and facts on one quiet line. */
@container shell-main (max-width: 760px) {
  .run-row {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 6px var(--pn-space-3);
  }

  .say {
    flex: 1 0 100%;
  }

  .c {
    font-size: var(--pn-text-xs);
  }

  .c:empty {
    display: none;
  }

  .end {
    margin-left: auto;
  }

  .pn-chev {
    display: none;
  }
}
</style>
