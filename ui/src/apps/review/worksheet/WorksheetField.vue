<script setup lang="ts">
// One question of the venue form. A rating stays blank with the panel's median
// beside it; a text field holds the panel's draft until the reviewer edits or
// confirms it. Nothing the panel returns ever lands in the value by itself.
import { computed, ref, watch } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import type { Answer, FieldCitation, WorksheetField } from './api'

const props = defineProps<{ field: WorksheetField; activeSpan: string | null }>()
const emit = defineEmits<{
  set: [fieldId: string, body: { value?: Answer | null; confirmed?: boolean; discard_suggestion?: boolean }]
  revise: [fieldId: string, note: string]
}>()
const record = useRecord()

const draft = ref(typeof props.field.value === 'string' ? props.field.value : '')
const editing = ref(false)
const sending = ref(false)
const note = ref('')

const committeeOnly = computed(() => /\b(committee|confidential|chairs?|pc only)\b/i.test(props.field.question))
const inputId = computed(() => `ws-${props.field.fieldId}`)
const median = computed(() => (props.field.kind === 'choice' && props.field.panelValue ? props.field.options.indexOf(String(props.field.panelValue)) + 1 : null))
const usedMedian = computed(() => props.field.value !== null && props.field.value === props.field.panelValue)
const state = computed(() => {
  const f = props.field
  if (f.origin === 'you') return { label: 'Yours', tone: 'strong' as const }
  if (f.origin === 'panel' && f.confirmed) return { label: 'Confirmed', tone: 'ok' as const }
  if (f.origin === 'panel') return { label: 'Panel draft', tone: 'warn' as const }
  return null
})

// A poll must not rewrite text the reviewer is typing.
watch(
  () => props.field.value,
  (v) => {
    if (!editing.value) draft.value = typeof v === 'string' ? v : ''
  },
)

function saveText(): void {
  editing.value = false
  if (draft.value !== props.field.value) emit('set', props.field.fieldId, { value: draft.value })
}

function sendBack(): void {
  const text = note.value.trim()
  if (!text) return
  emit('revise', props.field.fieldId, text)
  note.value = ''
  sending.value = false
}

function open(c: FieldCitation, target: EventTarget | null): void {
  record?.openCitation({ spanId: c.spanId, eventId: null, quote: c.quote, status: c.status }, target as HTMLElement | null)
}
</script>

<template>
  <li :class="['field', { private: committeeOnly }]" :aria-labelledby="`${inputId}-q`" :data-field="field.fieldId">
    <header class="head">
      <h3 :id="`${inputId}-q`">{{ field.question }}</h3>
      <PBadge v-if="committeeOnly" tone="strong" mono>Committee only</PBadge>
      <PBadge v-if="state" :tone="state.tone">{{ state.label }}</PBadge>
      <span v-if="field.required" class="req">Required</span>
      <span v-else class="opt">Optional</span>
    </header>
    <p v-if="field.instructions" class="hint">{{ field.instructions }}</p>

    <!-- A rating: blank until the reviewer sets it, the median beside it. -->
    <div v-if="field.kind === 'choice'" class="rate">
      <div class="opts" role="radiogroup" :aria-labelledby="`${inputId}-q`" :aria-required="field.required">
        <label v-for="o in field.options" :key="o" class="pn-check">
          <input type="radio" :name="inputId" :value="o" :checked="field.value === o" @change="emit('set', field.fieldId, { value: o })" />
          <span>{{ o }}</span>
        </label>
      </div>
      <aside v-if="field.panelValue !== null" class="median" aria-label="Panel position">
        <span class="pn-label">Panel median</span>
        <span class="line">
          <PScoreCell :value="median" :min="1" :max="field.options.length" :title="`Median of ${field.question}`" />
          <span>{{ field.panelLabel }}</span>
          <span v-if="field.panelSpread !== null" class="spread" :class="{ hot: field.panelSpread >= 2 }">spread {{ field.panelSpread }}</span>
        </span>
        <PButton size="sm" :disabled="usedMedian" @click="emit('set', field.fieldId, { value: field.panelValue })">Use panel median</PButton>
      </aside>
    </div>

    <!-- A confirmation: only the reviewer can check it. -->
    <label v-else-if="field.kind === 'confirm'" class="pn-check confirm">
      <input type="checkbox" :checked="field.value === true" @change="emit('set', field.fieldId, { value: ($event.target as HTMLInputElement).checked })" />
      <span>{{ field.value === true ? 'Confirmed by you' : 'Confirm' }}</span>
    </label>

    <!-- Text: the panel's draft until the reviewer edits or confirms it. -->
    <template v-else>
      <textarea
        :id="inputId"
        v-model="draft"
        class="pn-input text"
        rows="7"
        :aria-labelledby="`${inputId}-q`"
        placeholder="Write your answer."
        @focus="editing = true"
        @blur="saveText"
      />
      <div class="acts">
        <PButton v-if="field.origin === 'panel' && !field.confirmed" size="sm" variant="primary" icon="check" @click="emit('set', field.fieldId, { confirmed: true })">Confirm as mine</PButton>
        <PButton v-if="field.origin === 'panel' && field.confirmed" size="sm" variant="ghost" @click="emit('set', field.fieldId, { confirmed: false })">Undo confirm</PButton>
        <PButton v-if="field.origin && field.panelValue !== null" size="sm" :disabled="field.revising || sending" @click="sending = true">Send back to the writer</PButton>
        <span v-if="field.revising" class="writing" role="status">The writer is revising this section.</span>
      </div>
      <p v-if="field.reviseError" class="err" role="alert">The writer could not revise it: {{ field.reviseError }}</p>
      <form v-if="sending" class="note" @submit.prevent="sendBack">
        <label :for="`${inputId}-note`">What should change?</label>
        <textarea :id="`${inputId}-note`" v-model="note" class="pn-input" rows="2" />
        <span class="acts">
          <PButton size="sm" variant="primary" type="submit" :disabled="!note.trim()">Send</PButton>
          <PButton size="sm" variant="ghost" @click="sending = false">Cancel</PButton>
        </span>
      </form>
      <section v-if="field.suggestion" class="suggest" aria-label="Suggested revision">
        <span class="pn-label">Suggested revision</span>
        <p class="text-body">{{ field.suggestion.text }}</p>
        <div class="acts">
          <PButton size="sm" variant="primary" @click="emit('set', field.fieldId, { value: field.suggestion!.text })">Use this revision</PButton>
          <PButton size="sm" variant="ghost" @click="emit('set', field.fieldId, { discard_suggestion: true })">Discard</PButton>
        </div>
      </section>
    </template>

    <ol v-if="field.citations.length" class="cites" aria-label="Evidence behind this answer">
      <li v-for="(c, i) in field.citations" :key="i" :class="{ active: activeSpan === c.spanId }">
        <button type="button" class="q" :data-connect="activeSpan === c.spanId ? 'from' : undefined" @click="open(c, $event.currentTarget)">“{{ c.quote }}”</button>
        <VerifyMark :status="c.status" />
      </li>
    </ol>
  </li>
</template>

<style scoped>
.field {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-5) 0;
  border-bottom: 1px solid var(--pn-border);
}

.field.private {
  padding-inline: var(--pn-space-4);
  background: var(--pn-surface-muted);
  border: 1px dashed var(--pn-border-strong);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-1) var(--pn-space-2);
}

h3 {
  margin-right: auto;
  font-size: var(--pn-text-lg);
  letter-spacing: -0.01em;
}

.req,
.opt {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.hint {
  max-width: var(--pn-reading-measure);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.rate {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: var(--pn-space-3) var(--pn-space-6);
}

.opts {
  display: flex;
  flex: 1 1 320px;
  flex-direction: column;
  gap: 6px;
}

.median {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
}

.line {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: var(--pn-text-sm);
}

.spread.hot {
  color: var(--pn-signal);
}

.spread {
  color: var(--pn-text-muted);
}

.text {
  font-family: var(--pn-font-read);
  font-size: var(--pn-read-size);
  line-height: 1.55;
  max-width: var(--pn-reading-measure);
}

.acts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

.writing {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.err {
  font-size: var(--pn-text-sm);
  color: var(--pn-danger);
}

.note {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-width: var(--pn-reading-measure);
  font-size: var(--pn-text-sm);
}

.suggest {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  max-width: var(--pn-reading-measure);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-3) var(--pn-space-3);
  border-left: 3px solid var(--pn-accent);
  background: var(--pn-surface-muted);
}

.text-body {
  font-family: var(--pn-font-read);
  font-size: var(--pn-read-size);
  line-height: 1.55;
  white-space: pre-wrap;
}

.cites {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0;
  padding-left: 1.6em;
  max-width: var(--pn-reading-measure);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.q {
  margin-right: 6px;
  padding: 1px 4px;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: italic 400 var(--pn-text-md) var(--pn-font-read);
  text-align: left;
  cursor: pointer;
}

.active .q {
  background: var(--pn-hl-on);
}

.q:hover {
  background: var(--pn-hl);
}

.q:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 1px;
}

@media (max-width: 700px) {
  .field {
    padding-block: var(--pn-space-4);
  }

  .field.private {
    padding-inline: var(--pn-space-3);
  }
}
</style>
