<script setup lang="ts">
// The launch card: what will run, how long it tends to take, what still
// blocks it, and the start button.
import { computed } from 'vue'
import { useRunsStore } from '../../../kernel/stores/runs'
import PButton from '../../../kernel/ui/PButton.vue'
import POwn from '../../../kernel/ui/POwn.vue'
import { formatDuration } from '../../../kernel/ui/status'

const props = defineProps<{
  submission: string
  program: string
  role: string
  count: number
  panels: number
  chair: string
  defaultTitle: string | null
  blocker: string | null
  /** The analysis is still running. The launch waits unless you choose to go without it. */
  analysisHold: boolean
  notes: string[]
  failure: string | null
  launching: boolean
}>()
const title = defineModel<string>('title', { required: true })
defineEmits<{ start: []; 'skip-analysis': [] }>()
const runs = useRunsStore()

// Estimate from finished review runs on this server, not from a model.
const estimate = computed(() => {
  const secs = runs.items
    .filter((r) => r.app === 'review' && r.status === 'completed')
    .map((r) => Number(r.usage.wall_seconds))
    .filter((s) => Number.isFinite(s) && s > 0)
  if (!secs.length) return null
  secs.sort((a, b) => a - b)
  return { median: secs[Math.floor(secs.length / 2)]!, n: secs.length }
})
const label = computed(() => (props.count > 1 ? `Start ${props.count} panels` : 'Start panel'))
</script>

<template>
  <POwn by="you" label="Your choices" class="card">
    <label v-if="defaultTitle !== null" class="f">
      <span>Title</span>
      <input v-model="title" class="pn-input" :placeholder="defaultTitle" />
    </label>
    <dl>
      <dt>Submission</dt>
      <dd>{{ submission }}</dd>
      <dt>Program</dt>
      <dd>{{ program }}</dd>
      <dt>Role</dt>
      <dd>{{ role }}</dd>
      <dt>Panels</dt>
      <dd>{{ panels === 1 ? 'One panel' : `Ensemble of ${panels} panels` }}</dd>
      <dt>Chair</dt>
      <dd>{{ chair }}</dd>
      <dt>Time</dt>
      <dd v-if="estimate">
        About {{ formatDuration(estimate.median * panels) }}{{ count > 1 ? ' each' : '' }}<template v-if="panels > 1"> ({{ panels }} × {{ formatDuration(estimate.median) }})</template>,
        from the median of {{ estimate.n }} finished {{ estimate.n === 1 ? 'review' : 'reviews' }} here
      </dd>
      <dd v-else class="pn-faint">No finished review yet to estimate from</dd>
    </dl>
    <p v-for="n in notes" :key="n" class="note pn-muted">{{ n }}</p>
    <p v-if="blocker" class="note pn-faint">{{ blocker }}</p>
    <div v-else-if="analysisHold" class="note hold">
      <p class="pn-faint">The analysis of this submission is still running. Panelists query it during the review.</p>
      <button type="button" class="skip" @click="$emit('skip-analysis')">Start without analysis</button>
    </div>
    <p v-if="failure" class="fail" role="alert">{{ failure }}</p>
    <PButton variant="primary" size="lg" icon="play" :disabled="!!blocker || analysisHold" :loading="launching" @click="$emit('start')">{{ label }}</PButton>
  </POwn>
</template>

<style scoped>
.card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: var(--pn-space-5) var(--pn-space-5) var(--pn-space-5) calc(var(--pn-space-5) + var(--pn-rule-own));
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  box-shadow: var(--pn-shadow-sheet);
  overflow: hidden;
}
.card :deep(.body) { display: flex; flex-direction: column; gap: 12px; }

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

dl {
  margin: 0;
  display: grid;
  grid-template-columns: 92px minmax(0, 1fr);
  font-size: var(--pn-text-sm);
}

dt,
dd {
  padding: 8px 0;
  border-top: 1px solid var(--pn-border);
}

dt {
  color: var(--pn-text-faint);
  font-stretch: 92%;
}

dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.note,
.fail {
  font-size: var(--pn-text-sm);
}

.fail {
  color: var(--pn-danger);
}

.skip {
  min-height: var(--pn-control-height);
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: inherit;
  text-decoration: underline;
  cursor: pointer;
}
</style>
