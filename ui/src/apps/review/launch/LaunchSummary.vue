<script setup lang="ts">
// Beside the steps: your choices so far, a line per step, and the start bar.
// The bar turns to ink only once nothing blocks the start; it says where the
// seats run and what a run tends to take here.
import { computed } from 'vue'
import { useRunsStore } from '../../../kernel/stores/runs'
import PButton from '../../../kernel/ui/PButton.vue'
import PDecision from '../../../kernel/ui/PDecision.vue'
import { formatDuration, formatTokens } from '../../../kernel/ui/status'
import type { Casting } from '../api'
import ChoicePath from './ChoicePath.vue'
import { launchEstimate, roughly, seatPlaces, whereLine } from './estimate'

const props = withDefaults(
  defineProps<{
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
    casting?: Casting | null
    /** The first step that still needs you, or null when every step is set. */
    open?: number | null
    /** Where to fix what blocks the start, when it is fixed elsewhere. */
    fix?: { label: string; to: string } | null
  }>(),
  { casting: null, open: null, fix: null },
)
const title = defineModel<string>('title', { required: true })
defineEmits<{ start: []; 'skip-analysis': [] }>()
const runs = useRunsStore()

const estimate = computed(() => launchEstimate(runs.items))
const places = computed(() => seatPlaces(props.casting))
const where = computed(() => whereLine(places.value))
const cast = computed(() => {
  const { local, cloud } = places.value
  if (!props.casting) return 'Not loaded yet'
  return `${local.length + cloud.length} seats, ${local.length} local and ${cloud.length} cloud`
})
const costs = computed(() => {
  const e = estimate.value
  if (!e) return null
  const k = props.panels
  let line = `About ${formatDuration(roughly(e.seconds * k))}`
  if (k > 1) line += ` (${k} × ${formatDuration(roughly(e.seconds))})`
  if (props.count > 1) line += ' each'
  if (e.tokens) line += `, ${formatTokens(e.tokens * k)} tokens`
  if (e.cost !== null) line += e.cost > 0 ? `, about $${(e.cost * k).toFixed(2)}` : ', no metered cost'
  return `${line}. The median of ${e.n} finished ${e.n === 1 ? 'review' : 'reviews'} here.`
})

const legs = computed(() => [
  { href: '#launch-input', name: 'What the panel reads', lines: [props.program, props.submission] },
  { href: '#launch-panel', name: 'How it works for you', lines: [`${props.role}, ${props.panels === 1 ? 'one panel' : `an ensemble of ${props.panels}`}`, props.chair] },
  { href: '#launch-cast', name: 'Cast and cost', lines: [cast.value] },
])

const ready = computed(() => !props.blocker && !props.analysisHold)
const state = computed(() => (props.launching ? 'working' : props.analysisHold && !props.blocker ? 'working' : ready.value ? 'waiting' : 'done'))
const eyebrow = computed(() => {
  if (props.launching) return 'Starting the panel'
  if (props.blocker) return props.open ? `Finish step ${props.open} first` : 'Not ready yet'
  if (props.analysisHold) return 'The analysis is still running'
  return undefined
})
const heading = computed(() => {
  const each = props.panels > 1 ? `, ${props.panels} panels each` : ''
  if (props.count > 1) return `Start ${props.count} reviews, one per source${each}`
  return props.panels > 1 ? `Start the ensemble of ${props.panels} panels` : 'Start the panel'
})
const label = computed(() => (props.count > 1 ? `Start ${props.count} reviews` : 'Start panel'))
const mod = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'
</script>

<template>
  <aside class="summary" aria-label="Your choices">
    <ChoicePath :legs="legs" :open="open">
      <label v-if="defaultTitle !== null" class="f">
        <span>Title <span class="pn-faint">optional</span></span>
        <input v-model="title" class="pn-input" :placeholder="defaultTitle" />
      </label>
    </ChoicePath>

    <PDecision :state="state" :eyebrow="eyebrow" :title="heading" class="start">
      <p v-if="where" class="fact">{{ where }}</p>
      <p v-if="costs" class="fact">{{ costs }}</p>
      <p v-else class="fact pn-faint">No finished review here yet to estimate the time from.</p>
      <p v-for="n in notes" :key="n" class="note">{{ n }}</p>
      <p v-if="blocker" class="need">{{ blocker }}</p>
      <p v-else-if="analysisHold" class="need">Panelists query the analysis during the review, so the start waits for it unless you go without.</p>
      <p v-if="failure" class="fail" role="alert">{{ failure }}</p>
      <p v-if="ready && !launching" class="keys pn-faint"><kbd>{{ mod }}</kbd> <kbd>Enter</kbd> starts it from anywhere on this page.</p>
      <template v-if="(analysisHold && !blocker) || (blocker && fix)" #secondary>
        <PButton v-if="blocker && fix" variant="ghost" :to="fix.to">{{ fix.label }}</PButton>
        <PButton v-else variant="ghost" @click="$emit('skip-analysis')">Start without analysis</PButton>
      </template>
      <template #primary>
        <PButton variant="primary" size="lg" icon="play" :disabled="!!blocker || analysisHold" :loading="launching" @click="$emit('start')">{{ label }}</PButton>
      </template>
    </PDecision>
  </aside>
</template>

<style scoped>
.summary {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  min-width: 0;
}

.f {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  margin: var(--pn-space-2) 0 var(--pn-space-3);
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.start .fact,
.start .note,
.start .need,
.start .fail,
.start .keys {
  margin-top: var(--pn-space-1);
}

.fact {
  color: var(--pn-text);
}

.need {
  font-weight: 550;
  color: var(--pn-text);
}

.fail {
  color: var(--pn-danger);
}

.keys {
  font-size: var(--pn-text-xs);
}

kbd {
  padding: 0 4px;
  border: 1px solid var(--pn-border-strong);
  border-radius: 3px;
  font: 500 11px var(--pn-font-mono);
}
</style>
