<script setup lang="ts">
// One question of the venue form. A rating stays blank with the panel's median
// beside it; a text field holds the panel's draft until the reviewer edits or
// confirms it. Nothing the panel returns ever lands in the value by itself.
import { computed, ref, watch } from 'vue'
import PCite from '../../../kernel/record/PCite.vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import POwn from '../../../kernel/ui/POwn.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import type { Answer, FieldCitation, WorksheetField } from './api'
import { questionHint, questionTitle } from './words'

const props = defineProps<{ field: WorksheetField; activeSpan: string | null }>()
const emit = defineEmits<{
  set: [fieldId: string, body: { value?: Answer | null; confirmed?: boolean; discard_suggestion?: boolean }]
  revise: [fieldId: string, note: string]
}>()

const draft = ref(typeof props.field.value === 'string' ? props.field.value : '')
const editing = ref(false)
const sending = ref(false)
const note = ref('')

const committeeOnly = computed(() => /\b(committee|confidential|chairs?|pc only)\b/i.test(props.field.question))
const title = computed(() => questionTitle(props.field.question))
const hint = computed(() => questionHint(props.field.question, props.field.instructions))
const inputId = computed(() => `ws-${props.field.fieldId}`)
const median = computed(() => (props.field.kind === 'choice' && props.field.panelValue ? props.field.options.indexOf(String(props.field.panelValue)) + 1 : null))
const usedMedian = computed(() => props.field.value !== null && props.field.value === props.field.panelValue)
// Who wrote the answer as it stands: the panel's draft is hatched until the
// reviewer confirms or edits it, then it is theirs in solid ink.
const own = computed(() => {
  const f = props.field
  if (f.origin === 'panel' && !f.confirmed) return { by: 'panel' as const, label: 'Panel draft', meta: 'not yours yet' }
  if (f.origin === 'panel') return { by: 'you' as const, label: 'Yours · from panel draft', meta: undefined }
  return { by: 'you' as const, label: 'Yours', meta: f.origin === 'you' && typeof f.panelValue === 'string' ? 'edited' : undefined }
})
const panelDraft = computed(() => (typeof props.field.panelValue === 'string' && props.field.panelValue !== props.field.value ? props.field.panelValue : null))
const comparing = ref(false)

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

const cite = (c: FieldCitation) => ({ spanId: c.spanId, eventId: null, quote: c.quote, status: c.status })
</script>

<template>
  <li :class="['field', { private: committeeOnly }]" :aria-labelledby="`${inputId}-q`" :data-field="field.fieldId">
    <header class="head">
      <h3 :id="`${inputId}-q`">{{ title }}</h3>
      <PBadge v-if="committeeOnly" tone="strong" mono>Committee only</PBadge>
      <span v-if="field.required" class="req">Required</span>
      <span v-else class="opt">Optional</span>
    </header>
    <p v-if="hint" class="hint">{{ hint }}</p>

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
      <POwn :by="own.by" :label="own.label" :meta="own.meta" class="owned">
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
      </POwn>
      <div class="acts">
        <PButton v-if="field.origin === 'panel' && !field.confirmed" size="sm" variant="primary" icon="check" @click="emit('set', field.fieldId, { confirmed: true })">Confirm as mine</PButton>
        <PButton v-if="field.origin === 'panel' && field.confirmed" size="sm" variant="ghost" @click="emit('set', field.fieldId, { confirmed: false })">Undo confirm</PButton>
        <PButton v-if="field.origin && field.panelValue !== null" size="sm" :disabled="field.revising || sending" @click="sending = true">Send back to the writer</PButton>
        <PButton v-if="own.by === 'you' && panelDraft" size="sm" variant="ghost" :aria-expanded="comparing" @click="comparing = !comparing">{{ comparing ? 'Hide the draft' : 'Compare with draft' }}</PButton>
        <span v-if="field.revising" class="writing" role="status">The writer is revising this section.</span>
      </div>
      <POwn v-if="comparing && panelDraft" by="panel" label="Panel draft" meta="as the writer left it" class="owned">
        <p class="text-body">{{ panelDraft }}</p>
      </POwn>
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
      <li v-for="(c, i) in field.citations" :key="i" :class="{ active: activeSpan === c.spanId }" :data-connect="activeSpan === c.spanId ? 'from' : undefined">
        <PCite :quote="c.quote" :status="c.status" :citation="cite(c)" :lines="2" />
      </li>
    </ol>
  </li>
</template>

<style scoped>
/* One question of the form, as a card: its number, the question, then the
   answer in the ink of whoever owns it. */
.field {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-5);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  scroll-margin-top: 11rem;
  counter-increment: field;
}

.field.private {
  background: var(--pn-surface-muted);
  border-style: dashed;
  border-color: var(--pn-border-strong);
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
  letter-spacing: -0.016em;
}

h3::before {
  content: counter(field, decimal-leading-zero);
  margin-right: 12px;
  font: 500 13px var(--pn-font-mono);
  letter-spacing: 0;
  color: var(--pn-text-faint);
  vertical-align: 0.15em;
}

.req,
.opt {
  font-size: 12.5px;
  font-stretch: 92%;
  letter-spacing: 0.012em;
  color: var(--pn-text-faint);
}

.hint {
  max-width: var(--pn-reading-measure);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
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
  color: var(--pn-text);
  text-decoration: underline 2px var(--pn-signal);
  text-underline-offset: 3px;
}

.spread {
  color: var(--pn-text-muted);
}

.owned {
  max-width: var(--pn-reading-measure);
}

.text {
  width: 100%;
  border-color: var(--pn-border);
  background: var(--pn-bg);
  font-size: var(--pn-text-md);
  line-height: 1.6;
  /* The draft is read before it is confirmed, so the box grows to hold it. */
  field-sizing: content;
  min-height: 7lh;
  max-height: min(60vh, 34lh);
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
  padding: var(--pn-space-3) var(--pn-space-4);
  border-left: 3px solid var(--pn-accent);
  border-radius: var(--pn-radius);
  background: var(--pn-accent-soft);
}

.text-body {
  margin: 0;
  font-size: var(--pn-text-md);
  line-height: 1.6;
  white-space: pre-wrap;
}

.cites {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: var(--pn-space-1) 0 0;
  padding: var(--pn-space-3) 0 0;
  border-top: 1px solid var(--pn-border);
  max-width: var(--pn-reading-measure);
  list-style: none;
}

.cites li {
  padding: 3px 6px;
  margin-inline: -6px;
  border-radius: var(--pn-radius-sm);
}

.cites li.active {
  background: var(--pn-hl-on);
}

@media (max-width: 700px) {
  .field {
    padding: var(--pn-space-4);
  }
}
</style>
