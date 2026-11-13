<script setup lang="ts">
// Beside the batch steps: your choices, then the start bar. It says where the
// seats run and, from the reviews that finished here, about how long the whole
// folder takes at the pace you chose.
import { computed } from 'vue'
import { useRunsStore } from '../../../kernel/stores/runs'
import PButton from '../../../kernel/ui/PButton.vue'
import PDecision from '../../../kernel/ui/PDecision.vue'
import { formatDuration, formatTokens } from '../../../kernel/ui/status'
import type { Casting } from '../api'
import ChoicePath from '../launch/ChoicePath.vue'
import { launchEstimate, roughly, seatPlaces, whereLine } from '../launch/estimate'

const props = defineProps<{
  program: string
  role: string
  papers: string
  /** Submissions the folder makes. */
  count: number
  concurrency: number
  casting: Casting | null
  open: number | null
  blocker: string | null
  error: string | null
  sending: boolean
}>()
const label = defineModel<string>('label', { required: true })
defineEmits<{ start: [] }>()
const runs = useRunsStore()

const places = computed(() => seatPlaces(props.casting))
const where = computed(() => whereLine(places.value))
const seats = computed(() => {
  const { local, cloud } = places.value
  return props.casting ? `${local.length + cloud.length} seats a paper, ${local.length} local and ${cloud.length} cloud` : 'Not loaded yet'
})
const costs = computed(() => {
  const e = launchEstimate(runs.items)
  if (!e) return null
  const n = Math.max(1, props.count)
  const rounds = Math.ceil(n / props.concurrency)
  let line = `About ${formatDuration(roughly(e.seconds * rounds))}`
  if (n > 1) line += ` for ${n} papers, ${props.concurrency} at a time (about ${formatDuration(roughly(e.seconds))} a paper)`
  if (e.tokens) line += `, ${formatTokens(e.tokens * n)} tokens`
  if (e.cost !== null) line += e.cost > 0 ? `, about $${(e.cost * n).toFixed(2)}` : ', no metered cost'
  return `${line}. The median of ${e.n} finished ${e.n === 1 ? 'review' : 'reviews'} here.`
})

const legs = computed(() => [
  { href: '#batch-program', name: 'Program and role', lines: [props.program, props.role] },
  { href: '#batch-papers', name: 'Papers', lines: [props.papers] },
  { href: '#batch-pace', name: 'Pace and cast', lines: [`${props.concurrency} at a time`, seats.value] },
])
const state = computed(() => (props.sending ? 'working' : props.blocker ? 'done' : 'waiting'))
const eyebrow = computed(() => {
  if (props.sending) return 'Sending the papers'
  if (props.blocker) return props.open ? `Finish step ${props.open} first` : 'Not ready yet'
  return undefined
})
const panels = computed(() => (props.count ? `${props.count} ${props.count === 1 ? 'panel' : 'panels'}` : 'the batch'))
const mod = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'
</script>

<template>
  <aside class="summary" aria-label="Your choices">
    <ChoicePath :legs="legs" :open="open">
      <label class="f">
        <span>Label <span class="pn-faint">optional</span></span>
        <input v-model="label" class="pn-input" type="text" maxlength="120" :placeholder="program === 'None chosen' ? 'The program name' : program" />
      </label>
    </ChoicePath>

    <PDecision :state="state" :eyebrow="eyebrow" :title="count ? `Start ${panels}, one per paper` : 'Start the batch'" class="start">
      <p v-if="where" class="fact">{{ where }}</p>
      <p v-if="costs" class="fact">{{ costs }}</p>
      <p v-else class="fact pn-faint">Every paper runs a full panel. On local models that takes many minutes a paper.</p>
      <p v-if="blocker" class="need">{{ blocker }}</p>
      <p v-if="error" class="fail" role="alert">{{ error }}</p>
      <p v-if="!blocker && !sending" class="keys pn-faint"><kbd>{{ mod }}</kbd> <kbd>Enter</kbd> starts it from anywhere on this page.</p>
      <template #primary>
        <PButton type="submit" variant="primary" size="lg" icon="play" :disabled="!!blocker || sending" :loading="sending">Start {{ panels }}</PButton>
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

.start p {
  margin-top: var(--pn-space-1);
}

.fact,
.need {
  color: var(--pn-text);
}

.need {
  font-weight: 550;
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
