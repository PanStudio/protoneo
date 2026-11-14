<script setup lang="ts">
// One question of the venue form (spec 09): the question in the margin, then
// the answer. A rating is a scale you set yourself, with the panel's median as
// a pencil tick; a text answer starts as the panel's draft and is yours in ink
// once you accept or edit it. The margin says at a glance whose it is.
import { computed, nextTick, ref } from 'vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PVerdict, { type VerdictValue } from '../../../kernel/ui/PVerdict.vue'
import type { Answer, WorksheetField } from './api'
import CruxCard from './CruxCard.vue'
import FieldHints from './FieldHints.vue'
import TextAnswer from './TextAnswer.vue'
import { committeeOnly as forCommittee, questionHint, questionTitle, scaleOptions } from './words'

// `current`: the answer in hand, where the judging keys act; `open` lays its evidence out.
const props = defineProps<{ field: WorksheetField; activeSpan: string | null; current?: boolean; open?: boolean }>()
const emit = defineEmits<{
  set: [fieldId: string, body: { value?: Answer | null; confirmed?: boolean; discard_suggestion?: boolean }]
  revise: [fieldId: string, note: string]
}>()

const committeeOnly = computed(() => forCommittee(props.field.question))
const title = computed(() => questionTitle(props.field.question))
const hint = computed(() => questionHint(props.field.question, props.field.instructions))
const inputId = computed(() => `ws-${props.field.fieldId}`)

const scale = computed(() => (props.field.kind === 'choice' ? scaleOptions(props.field.options) : []))
const valueOf = (option: Answer | null) => scale.value.find((o) => o.option === option)?.value ?? null
const chosen = computed(() => valueOf(props.field.value))
const suggested = computed(() => valueOf(props.field.panelValue))
const reading = computed(() => scale.value.find((o) => o.value === chosen.value) ?? null)
// A numbered scale is settled by the median; a yes or no by the majority (the run's decision rule).
const tally = computed(() => (scale.value.length && scale.value.every((o) => typeof o.value === 'number') ? 'median' : 'majority'))
const usedMedian = computed(() => props.field.value !== null && props.field.value === props.field.panelValue)
const wordy = computed(() => scale.value.some((o) => o.label.length > 28))
// Five or more options leave no room for their words on a phone.
const crowded = computed(() => wordy.value || scale.value.length >= 5)
const median = computed(() => {
  const o = scale.value.find((x) => x.value === suggested.value)
  if (!o) return props.field.panelLabel
  return o.label.length > 28 ? String(o.value) : `${o.value} · ${o.label}`
})

function choose(v: VerdictValue): void {
  const o = scale.value.find((x) => x.value === v)
  if (o) emit('set', props.field.fieldId, { value: o.option })
}

const root = ref<HTMLElement | null>(null)
const text = ref<InstanceType<typeof TextAnswer> | null>(null)

// The edit key: a text answer opens for editing; a rating or a check takes focus.
async function edit(): Promise<void> {
  if (text.value) return text.value.edit()
  await nextTick()
  const el = root.value
  ;(el?.querySelector<HTMLElement>('input:checked') ?? el?.querySelector<HTMLElement>('input'))?.focus()
}
defineExpose({ edit })

// Whose the answer is as it stands: yours, still the panel's, or nobody's yet.
const stand = computed(() => {
  const f = props.field
  const empty = f.kind === 'confirm' ? f.value !== true : f.value === null || f.value === ''
  if (empty) return { by: 'none', word: f.required ? 'Needs you' : 'Open' }
  if (f.origin === 'panel' && !f.confirmed) return { by: 'panel', word: 'Panel draft' }
  return { by: 'you', word: 'Yours' }
})
</script>

<template>
  <li ref="root" :class="['field', `by-${stand.by}`, { private: committeeOnly, cur: current }]" :aria-labelledby="`${inputId}-q`" :aria-current="current ? 'true' : undefined" :data-field="field.fieldId" tabindex="-1">
    <header class="head">
      <h3 :id="`${inputId}-q`">{{ title }}</h3>
      <p class="meta">
        <span :class="['stand', stand.by]">
          <span v-if="stand.by !== 'none'" :class="['pn-sign', stand.by === 'you' ? 'pn-sign--ink' : 'pn-sign--pencil']" aria-hidden="true" />{{ stand.word }}
        </span>
        <PBadge v-if="committeeOnly" tone="strong" mono>Committee only</PBadge>
        <span class="req">{{ field.required ? 'Required' : 'Optional' }}</span>
      </p>
    </header>
    <p v-if="hint" class="hint">{{ hint }}</p>

    <!-- A rating: blank until you set it, the panel's median a pencil tick. -->
    <div v-if="field.kind === 'choice'" :class="['rate', { wordy, crowded }]">
      <PVerdict :model-value="chosen" :options="scale" label="Your answer" :suggested="suggested" :suggested-by="`The panel's ${tally}`" @update:model-value="choose" />
      <p v-if="reading" class="reading"><b>{{ reading.value }}</b> {{ reading.label }}</p>
      <p v-if="field.panelValue !== null" class="median">
        <span class="tick" aria-hidden="true" />
        <span>Panel {{ tally }}</span> <b>{{ median }}</b>
        <span v-if="field.panelSpread !== null && (tally === 'median' || field.panelSpread > 0)" :class="['spread', { hot: field.panelSpread >= 2 }]">{{ tally === 'median' ? `spread ${field.panelSpread}` : 'split' }}</span>
        <PButton size="sm" variant="ghost" :disabled="usedMedian" @click="emit('set', field.fieldId, { value: field.panelValue })">Use panel {{ tally }}</PButton>
      </p>
      <details v-if="crowded" class="key">
        <summary>What each answer says</summary>
        <ol>
          <li v-for="o in scale" :key="String(o.value)" :class="{ on: o.value === chosen }"><b>{{ o.value }}</b> {{ o.label }}</li>
        </ol>
      </details>
      <CruxCard v-if="field.criterionId" :crux-id="`criterion:${field.criterionId}`" :title="field.question" :field="field" />
    </div>

    <!-- A confirmation: only you can check it. -->
    <label v-else-if="field.kind === 'confirm'" class="pn-check confirm">
      <input type="checkbox" :checked="field.value === true" @change="emit('set', field.fieldId, { value: ($event.target as HTMLInputElement).checked })" />
      <span>{{ field.value === true ? 'Confirmed by you' : 'Confirm' }}</span>
    </label>

    <TextAnswer v-else ref="text" :field="field" :active-span="activeSpan" :input-id="inputId" :open="open" @set="(id, body) => emit('set', id, body)" @revise="(id, note) => emit('revise', id, note)" />
    <FieldHints :field-id="field.fieldId" />
  </li>
</template>

<style scoped>
/* A question of the form as a page section, not a card: the number and whose
   it is in the margin, the question set as a heading, the answer under it. */
.field {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--pn-space-3);
  padding: var(--pn-space-5) 0 var(--pn-space-6) 4.5rem;
  border-top: 1px solid var(--pn-border);
  scroll-margin-top: 11.75rem;
  counter-increment: field;
}

.field::before {
  content: counter(field, decimal-leading-zero);
  position: absolute;
  top: calc(var(--pn-space-5) + 2px);
  left: 0;
  font: 500 var(--pn-text-lg) var(--pn-font-display);
  font-variant-numeric: tabular-nums;
  color: var(--pn-text-faint);
}

.field.by-you::before {
  color: var(--pn-ink);
}

.field:focus {
  outline: none;
}

/* The answer in hand: a nib in the margin points at it. */
.field.cur::before {
  color: var(--pn-ink);
  text-decoration: underline 2px var(--pn-ink);
  text-underline-offset: 6px;
}

.field.cur {
  background: linear-gradient(to right, color-mix(in oklch, var(--pn-ink-soft) 70%, transparent), transparent 4.5rem);
}

/* The margin rule: ink when the answer is yours, hatched while it is a draft. */
.field::after {
  content: '';
  position: absolute;
  top: calc(var(--pn-space-5) + 2.2rem);
  left: 0.35rem;
  width: 3px;
  height: 2.5rem;
  border-radius: 2px;
}

.field.by-you::after {
  background: var(--pn-ink);
}

.field.by-panel::after {
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.field.private {
  padding-inline-end: var(--pn-space-4);
  border-top-style: dashed;
  border-top-color: var(--pn-border-strong);
  background: linear-gradient(to bottom, var(--pn-surface-muted), transparent 12rem);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--pn-space-1) var(--pn-space-3);
}

h3 {
  margin-right: auto;
  font-size: var(--pn-text-lg);
  font-weight: 600;
  letter-spacing: -0.014em;
  line-height: 1.3;
}

.meta {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-3);
  margin: 0;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.stand {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-weight: 650;
}

.stand.you {
  color: var(--pn-ink);
}

.stand.panel {
  color: var(--pn-text-muted);
}

.stand.none {
  color: var(--pn-text);
}

.hint {
  max-width: var(--pn-reading-measure);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  color: var(--pn-text-muted);
}

.rate {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  max-width: var(--pn-reading-measure);
  container-type: inline-size;
}

/* Long option words clamp under the scale; the reading line and the key below
   carry them whole. */
.rate :deep(.word) {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
}

/* The scale's own key repeats the line under it, which says more. */
.rate :deep(.key) {
  display: none;
}

@container (max-width: 520px) {
  .rate.wordy :deep(.word) {
    display: none;
  }
}

@container (max-width: 420px) {
  .rate.crowded :deep(.word) {
    display: none;
  }
}

.reading {
  margin: 0;
  padding-left: var(--pn-space-3);
  border-left: 3px solid var(--pn-ink);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

.reading b {
  margin-right: 6px;
  color: var(--pn-ink);
  font-family: var(--pn-font-display);
}

.median {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px var(--pn-space-2);
  margin: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.median .tick {
  width: 18px;
  height: 4px;
  border-radius: 1px;
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.median b {
  color: var(--pn-text);
  font-weight: 600;
}

.spread {
  color: var(--pn-text-muted);
  font-family: var(--pn-font-mono);
  font-size: 12px;
}

.spread.hot {
  color: var(--pn-text);
  text-decoration: underline 2px var(--pn-signal);
  text-underline-offset: 3px;
}

.key summary {
  width: fit-content;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
  cursor: pointer;
}

.key ol {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: var(--pn-space-2) 0 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-sm);
  line-height: 1.45;
  color: var(--pn-text-muted);
}

.key b {
  display: inline-block;
  min-width: 1.6em;
  font-family: var(--pn-font-display);
  color: var(--pn-text);
}

.key li.on {
  color: var(--pn-text);
}

.key li.on b {
  color: var(--pn-ink);
}

.confirm {
  width: fit-content;
}

@media (max-width: 700px) {
  .field {
    padding-left: 0;
    padding-top: calc(var(--pn-space-5) + 1.75rem);
  }

  .field::before {
    top: var(--pn-space-4);
    font-size: var(--pn-text-md);
  }

  .field::after {
    top: calc(var(--pn-space-4) + 0.55rem);
    left: 2.25rem;
    width: 2rem;
    height: 3px;
  }
}

/* A phone: the tally scrolls away with the form, so an answer lands at the top. */
@media (max-width: 600px) {
  .field {
    scroll-margin-top: var(--pn-space-2);
  }
}
</style>
