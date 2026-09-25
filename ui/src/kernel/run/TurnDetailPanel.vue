<script setup lang="ts">
// Full record of one turn: models, output, prompt and transcript.
import type { TurnDetail } from './adapters'
import { formatMs, statusLabel, statusTone, type Roster } from './display'

defineProps<{ detail: TurnDetail | null; roster: Roster; loading: boolean; error: string | null }>()
const emit = defineEmits<{ close: [] }>()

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
      <dl class="facts">
        <dt>Participant</dt>
        <dd>{{ roster.label(detail.participantId) }}</dd>
        <dt>Turn</dt>
        <dd class="mono">{{ detail.turnId }}</dd>
        <dt>Status</dt>
        <dd><span class="pn-badge" :data-tone="statusTone(detail.status)">{{ statusLabel(detail.status) }}</span></dd>
        <dt>Model</dt>
        <dd>
          {{ detail.modelServed ?? detail.modelRequested ?? 'none' }}
          <span v-if="detail.modelServed && detail.modelRequested && detail.modelServed !== detail.modelRequested" class="pn-error">
            (requested {{ detail.modelRequested }})
          </span>
        </dd>
        <dt v-if="detail.latencyMs !== null">Latency</dt>
        <dd v-if="detail.latencyMs !== null">{{ formatMs(detail.latencyMs) }}</dd>
        <dt>Attempts</dt>
        <dd>{{ detail.attempts }}</dd>
      </dl>
      <details v-if="show(detail.output)" open>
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
  font-size: 12px;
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
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
