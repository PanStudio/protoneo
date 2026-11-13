<script setup lang="ts">
// Full record of one turn: models, output, prompt and transcript.
import POwn from '../ui/POwn.vue'
import type { TurnDetail } from './adapters'
import { computed } from 'vue'
import { formatMs, statusLabel, statusTone, turnFailure, type Roster } from './display'
import ToolCallList from './ToolCallList.vue'

const props = defineProps<{ detail: TurnDetail | null; roster: Roster; loading: boolean; error: string | null }>()
const emit = defineEmits<{ close: [] }>()
const failure = computed(() => (props.detail?.error ? turnFailure(props.detail.error) : null))

function show(value: unknown): string {
  if (value === null || value === undefined) return ''
  return typeof value === 'string' ? value : JSON.stringify(value, null, 2)
}
</script>

<template>
  <section class="pn-panel" aria-labelledby="turn-detail-heading">
    <header class="top">
      <h2 id="turn-detail-heading">Turn details</h2>
      <button type="button" class="pn-btn" @click="emit('close')">Close</button>
    </header>
    <p v-if="loading" class="pn-muted">Loading turn.</p>
    <p v-else-if="error" class="pn-error">{{ error }}</p>
    <template v-else-if="detail">
      <POwn
        :by="roster.human?.(detail.participantId) ? 'you' : 'panel'"
        :label="roster.label(detail.participantId)"
        :meta="detail.modelServed ?? detail.modelRequested ?? detail.turnId"
      >
        <dl class="facts">
          <dt>Turn</dt>
          <dd class="mono">{{ detail.turnId }}</dd>
          <dt>State</dt>
          <dd><span class="pn-badge" :data-tone="statusTone(detail.status)">{{ statusLabel(detail.status) }}</span></dd>
          <dt>Model</dt>
          <dd class="mono">
            {{ detail.modelServed ?? detail.modelRequested ?? 'none' }}
            <span v-if="detail.modelServed && detail.modelRequested && detail.modelServed !== detail.modelRequested" class="pn-error">
              (requested {{ detail.modelRequested }})
            </span>
          </dd>
          <dt v-if="detail.latencyMs !== null">Latency</dt>
          <dd v-if="detail.latencyMs !== null" class="mono">{{ formatMs(detail.latencyMs) }}</dd>
          <dt>Attempts</dt>
          <dd class="pn-num">{{ detail.attempts }}</dd>
        </dl>
      </POwn>
      <section v-if="detail.violations.length || detail.error" class="why" role="alert">
        <b>Why this turn was rejected</b>
        <p v-if="failure?.detail" class="says">{{ failure.says }} <RouterLink v-if="failure.fix" :to="failure.fix.to">{{ failure.fix.label }}</RouterLink></p>
        <ul>
          <li v-for="(v, i) in detail.violations" :key="i">{{ v }}</li>
          <li v-if="detail.error">{{ detail.error }}</li>
        </ul>
        <p v-if="detail.attempts > 1" class="pn-faint">The kernel retried it {{ detail.attempts - 1 }} {{ detail.attempts === 2 ? 'time' : 'times' }}; nothing from a rejected attempt entered the ledger.</p>
      </section>
      <ToolCallList :transcript="detail.transcript" />
      <details v-if="show(detail.output)" :open="!detail.violations.length">
        <summary>Output</summary>
        <pre>{{ show(detail.output) }}</pre>
      </details>
      <details v-if="show(detail.transcript)">
        <summary>Transcript</summary>
        <pre>{{ show(detail.transcript) }}</pre>
      </details>
      <details v-if="show(detail.prompt)">
        <summary>Prompt</summary>
        <pre>{{ show(detail.prompt) }}</pre>
      </details>
    </template>
  </section>
</template>

<style scoped>
.top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.top h2 {
  font-size: 14px;
}

.facts {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 2px var(--pn-space-3);
  margin: 0;
  font-size: 13px;
}

dt {
  color: var(--pn-text-muted);
}

dd {
  margin: 0;
  min-width: 0;
  overflow-wrap: anywhere;
}

.mono {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
}

summary {
  cursor: pointer;
  font-weight: 500;
}

pre {
  margin: var(--pn-space-2) 0 0;
  max-height: 360px;
  overflow: auto;
  padding: var(--pn-space-2);
  background: var(--pn-surface-muted);
  border-radius: var(--pn-radius);
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
  white-space: pre-wrap;
  word-break: break-word;
}

.why {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  border: 1px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.says {
  margin: 0;
  color: var(--pn-text);
}

.why ul {
  margin: 0;
  padding-left: 1.2em;
  color: var(--pn-text);
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
}
</style>
