<script setup lang="ts">
// A written answer (spec 09). The panel's draft is an exchange in pencil, read
// only until you act on it: accept it as it stands, edit it, set it aside or
// send it back to the writer. Accepted or edited, the edge fills with ink and
// the words are yours. Nothing the panel returns lands in the value by itself.
import { computed, nextTick, ref, watch } from 'vue'
import PCite from '../../../kernel/record/PCite.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PExchange, { type ExchangeState } from '../../../kernel/ui/PExchange.vue'
import AnswerBasis from './AnswerBasis.vue'
import type { Answer, FieldCitation, WorksheetField } from './api'
import { answerMode, draftOf } from './judging'

// `open` lays the evidence out: the answer is the one in hand.
const props = defineProps<{ field: WorksheetField; activeSpan: string | null; inputId: string; open?: boolean }>()
const emit = defineEmits<{
  // `done` says whether the save landed.
  set: [fieldId: string, body: { value?: Answer | null; confirmed?: boolean; discard_suggestion?: boolean }, done?: (ok: boolean) => void]
  revise: [fieldId: string, note: string]
}>()

const WRITER = "The panel's writer"
const text = ref(typeof props.field.value === 'string' ? props.field.value : '')
const editing = ref(false)
const writing = ref(false)
const sending = ref(false)
const comparing = ref(false)
const note = ref('')
const box = ref<HTMLTextAreaElement | null>(null)

const draft = computed(() => draftOf(props.field))
const mode = computed(() => answerMode(props.field))
const state = computed<ExchangeState>(() => ({ draft: 'idle', accepted: 'accepted', edited: 'edited', aside: 'rejected', own: 'idle' } as const)[mode.value])
const boxed = computed(() => mode.value === 'edited' || writing.value)
const statuses = computed(() => (props.field.citations.length ? props.field.citations.map((c) => c.status) : null))
const canSendBack = computed(() => !!props.field.origin && props.field.panelValue !== null)

// The words a save has in flight, so Save after the box's own blur does not
// send them twice. Held only until the save settles: a failed one can be sent again.
let sent: string | null = null

// A poll must not rewrite text you are typing.
watch(
  () => props.field.value,
  (v) => {
    sent = null
    if (!editing.value) text.value = typeof v === 'string' ? v : ''
  },
)
watch(mode, () => (writing.value = false))
// Save and Cancel while a draft is open in the box, or an edit of yours has focus.
const drafting = computed(() => (writing.value && (mode.value === 'draft' || mode.value === 'accepted')) || (editing.value && mode.value === 'edited'))

async function edit(): Promise<void> {
  text.value = typeof props.field.value === 'string' ? props.field.value : (draft.value ?? '')
  writing.value = true
  await nextTick()
  box.value?.focus()
}

function save(): void {
  editing.value = false
  if (text.value === props.field.value) writing.value = false
  else if (text.value !== sent) {
    const words = (sent = text.value)
    emit('set', props.field.fieldId, { value: words }, () => {
      if (sent === words) sent = null
    })
  }
}

function cancel(): void {
  editing.value = false
  writing.value = false
  text.value = typeof props.field.value === 'string' ? props.field.value : ''
  // An edit of yours stays boxed; leave it so the next keystroke is not lost to a poll.
  box.value?.blur()
}

function sendBack(): void {
  const words = note.value.trim()
  if (!words) return
  emit('revise', props.field.fieldId, words)
  note.value = ''
  sending.value = false
}

// The edit key: open the draft for editing, or go to the box you write in.
async function take(): Promise<void> {
  if ((mode.value === 'draft' || mode.value === 'accepted') && !writing.value) return edit()
  await nextTick()
  ;(box.value ?? document.getElementById(props.inputId))?.focus()
}
defineExpose({ edit: take })

const set = (body: { value?: Answer | null; confirmed?: boolean; discard_suggestion?: boolean }) => emit('set', props.field.fieldId, body)
const cite = (c: FieldCitation) => ({ spanId: c.spanId, eventId: null, quote: c.quote, status: c.status })
</script>

<template>
  <div class="answer">
    <div v-if="mode === 'own' || mode === 'aside'" class="mine pn-yours" :class="{ after: mode === 'aside' }">
      <label :for="inputId" class="mine-label"><span class="pn-sign pn-sign--ink" aria-hidden="true" />{{ mode === 'aside' ? 'Your own answer' : 'Your answer' }}</label>
      <textarea
        :id="inputId"
        v-model="text"
        class="pn-input text"
        rows="5"
        :aria-labelledby="`${inputId}-q`"
        placeholder="Write your answer."
        @focus="editing = true"
        @blur="save"
      />
    </div>

    <PExchange
      v-if="mode !== 'own'"
      kind="Draft"
      :who="WRITER"
      :state="state"
      :statuses="statuses"
      :lines="boxed ? 0 : mode === 'aside' ? 3 : 9"
      :quotes-open="open"
      :class="['draft', { aside: mode === 'aside' }]"
    >
      <template #aside><AnswerBasis :field="field" /></template>
      <textarea
        v-if="boxed"
        :id="inputId"
        ref="box"
        v-model="text"
        class="pn-input text inked"
        rows="7"
        :aria-labelledby="`${inputId}-q`"
        @focus="editing = true"
        @blur="save"
        @keydown.esc.prevent="drafting && cancel()"
      />
      <p v-else class="words">{{ mode === 'aside' ? draft : field.value }}</p>
      <template v-if="field.citations.length" #quotes>
        <ol class="cites" aria-label="Evidence behind this answer">
          <li v-for="(c, i) in field.citations" :key="i" :class="{ active: activeSpan === c.spanId }" :data-connect="activeSpan === c.spanId ? 'from' : undefined">
            <PCite :quote="c.quote" :status="c.status" :citation="cite(c)" :lines="2" />
          </li>
        </ol>
      </template>
      <template v-if="field.revising || field.reviseError || sending" #note>
        <p v-if="field.revising" class="writing" role="status">The writer is revising this answer.</p>
        <p v-if="field.reviseError" class="err" role="alert">The writer could not revise it: {{ field.reviseError }}</p>
        <form v-if="sending" class="back" @submit.prevent="sendBack">
          <label :for="`${inputId}-note`">What should change?</label>
          <textarea :id="`${inputId}-note`" v-model="note" class="pn-input" rows="2" />
          <span class="acts">
            <PButton size="sm" type="submit" icon="send" :disabled="!note.trim()">Send</PButton>
            <PButton size="sm" variant="ghost" @click="sending = false">Cancel</PButton>
          </span>
        </form>
      </template>
      <template #actions>
        <template v-if="mode === 'draft' && !writing">
          <PButton size="sm" icon="check" @click="set({ confirmed: true })">Accept</PButton>
          <PButton size="sm" variant="ghost" icon="edit" @click="edit">Edit</PButton>
          <PButton size="sm" variant="ghost" @click="set({ value: '' })">Set aside</PButton>
        </template>
        <template v-else-if="mode === 'accepted' && !writing">
          <PButton size="sm" variant="ghost" icon="edit" @click="edit">Edit</PButton>
          <PButton size="sm" variant="ghost" @click="set({ confirmed: false })">Undo accept</PButton>
        </template>
        <!-- Pressing either must not blur the box first, or the blur would save the edit. -->
        <template v-else-if="drafting">
          <PButton size="sm" icon="check" @mousedown.prevent @click="save">Save the edit</PButton>
          <PButton size="sm" variant="ghost" title="Esc" @mousedown.prevent @click="cancel">Cancel</PButton>
        </template>
        <template v-else-if="mode === 'edited'">
          <PButton size="sm" variant="ghost" :aria-expanded="comparing" @click="comparing = !comparing">{{ comparing ? 'Hide the draft' : 'Compare with the draft' }}</PButton>
          <PButton size="sm" variant="ghost" icon="refresh" @click="set({ value: null })">Restore the draft</PButton>
        </template>
        <PButton v-else-if="mode === 'aside'" size="sm" variant="ghost" icon="refresh" @click="set({ value: null })">Bring the draft back</PButton>
        <PButton v-if="canSendBack && mode !== 'aside'" size="sm" variant="ghost" icon="send" :disabled="field.revising || sending" @click="sending = true">Send back to the writer</PButton>
      </template>
    </PExchange>

    <PExchange v-if="comparing && mode === 'edited'" kind="Draft" :who="WRITER" when="as the writer left it" :lines="6" class="draft" dense>
      <p class="words">{{ draft }}</p>
    </PExchange>

    <PExchange v-if="field.suggestion" kind="Revision" :who="WRITER" title="Suggested revision" :lines="6" class="draft">
      <p v-if="field.suggestion.stale" class="stale" role="note">The answer changed after you sent it back, so this revision would undo that change. Send it back again to revise the answer as it is now.</p>
      <p class="words">{{ field.suggestion.text }}</p>
      <template #actions>
        <PButton v-if="!field.suggestion.stale" size="sm" icon="check" @click="set({ value: field.suggestion!.text })">Use this revision</PButton>
        <PButton v-else-if="canSendBack" size="sm" icon="send" :disabled="field.revising || sending" @click="sending = true">Send back again</PButton>
        <PButton size="sm" variant="ghost" @click="set({ discard_suggestion: true })">Discard</PButton>
      </template>
    </PExchange>
  </div>
</template>

<style scoped>
.answer {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  min-width: 0;
}

.draft {
  max-width: var(--pn-reading-measure);
}

.stale {
  margin: 0 0 var(--pn-space-2);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.words {
  margin: 0;
  font-size: var(--pn-text-md);
  line-height: 1.6;
  white-space: pre-wrap;
}

.aside .words {
  color: var(--pn-text-muted);
}

.mine {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  max-width: var(--pn-reading-measure);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-3) calc(var(--pn-edge) + var(--pn-space-3));
}

.mine::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: var(--pn-edge);
  border-radius: var(--pn-radius-md) 0 0 var(--pn-radius-md);
  background: var(--pn-ink);
}

.mine.after {
  order: 2;
}

.mine-label {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  color: var(--pn-ink);
}

.text {
  width: 100%;
  border-color: var(--pn-border);
  background: var(--pn-bg);
  font-size: var(--pn-text-md);
  line-height: 1.6;
  /* A draft is read before it is taken, so the box grows to hold it. */
  field-sizing: content;
  min-height: 5lh;
  max-height: min(60vh, 34lh);
}

.text.inked {
  border-color: var(--pn-ink-line);
  background: var(--pn-surface);
}

.writing {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.err {
  font-size: var(--pn-text-sm);
  color: var(--pn-danger);
}

.back {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: var(--pn-text-sm);
}

.acts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
}

.cites {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 0;
  padding: 0;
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
</style>
