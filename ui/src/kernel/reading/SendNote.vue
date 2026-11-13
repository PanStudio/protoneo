<script setup lang="ts">
// Sending one note into the run the room was opened from. The reader chooses a
// question or a note and who a question is for, and reads what the panel will
// receive before confirming: the chair as speaker, the note's words on one line
// as the record shows them, and the passages it cites. The note stays private;
// the run keeps a copy that cannot be taken back.
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useSourceNoun } from '../record/verify'
import { verificationLabel } from '../run/display'
import { useRunStore } from '../stores/run'
import { useSourceStore } from '../stores/source'
import PButton from '../ui/PButton.vue'
import PDialog from '../ui/PDialog.vue'
import POwn from '../ui/POwn.vue'
import { problemText } from './notes'
import { addressable, chairOf, outgoingCitations, SEND_KINDS, shownQuote, shownText, type NoteSendBody, type SendKind, type SentEvent } from './send'
import type { Note } from './types'

const props = defineProps<{
  note: Note
  runId: string
  sourceId: string
  send: (noteId: string, body: NoteSendBody) => Promise<SentEvent>
}>()
const open = defineModel<boolean>('open', { required: true })
const noun = useSourceNoun()

const run = useRunStore(props.runId)
const source = useSourceStore(props.sourceId)
const kind = ref<SendKind>('question')
const to = ref<string[]>([])
const busy = ref(false)
const error = ref<string | null>(null)
const sent = shallowRef<SentEvent | null>(null)

const chair = computed(() => chairOf(run.participants))
const panel = computed(() => addressable(run.participants))
const roleOf = (id: string) => run.participants.find((p) => p.participantId === id)?.role ?? id
const blocked = computed(() => {
  if (run.status === 'error') return `The run could not be read. ${problemText(run.error)}`
  if (run.status !== 'ready') return null
  if (run.isTerminal) return 'This run has ended, so nothing more can be added to its record.'
  if (!chair.value) return 'This run has no human chair to speak for you, so it cannot take a note.'
  return null
})
const ready = computed(() => run.status === 'ready' && !blocked.value)
const outgoing = computed(() => outgoingCitations(props.note, source.spans))
const seqOf = computed(() => new Map(source.spans.map((s) => [s.spanId, s])))
const addressed = computed(() => (kind.value === 'question' ? to.value : []))
const kindHint = computed(() => {
  if (kind.value === 'note') return SEND_KINDS[1]!.hint
  return addressed.value.length ? SEND_KINDS[0]!.hint : 'Addressed to no one, it asks nobody in particular to answer.'
})
const quoteLost = computed(() => !!props.note.anchor.quote && props.note.anchor.quote_status !== 'verified')

function where(spanId: string): string {
  const span = seqOf.value.get(spanId)
  return span ? `p. ${span.locator.page ?? '?'} · s:${String(span.seq).padStart(3, '0')}` : spanId
}

onMounted(() => {
  if (run.status === 'idle' || run.status === 'error') void run.load()
})

async function confirm(): Promise<void> {
  if (!ready.value || busy.value) return
  busy.value = true
  error.value = null
  try {
    sent.value = await props.send(props.note.note_id, { run_id: props.runId, kind: kind.value, addressed_to: [...addressed.value] })
  } catch (cause) {
    error.value = problemText(cause)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PDialog v-model:open="open" :title="sent ? 'Sent to the panel' : 'Send to the panel'" width="600px" :dismissible="!busy">
    <div v-if="sent" class="done">
      <p>
        The run recorded your {{ sent.kind }} as <span class="pn-mono">{{ sent.event_id }}</span>
        <template v-if="verificationLabel(sent.verification)">, {{ verificationLabel(sent.verification).toLowerCase() }}</template>.
        Your note is unchanged and still private.
      </p>
      <ul v-if="sent.citations.length" class="cites" aria-label="Recorded citations">
        <li v-for="(c, i) in sent.citations" :key="i">
          <span class="at pn-mono">{{ c.span_id ? where(c.span_id) : c.event_id }}</span>
          <POwn v-if="c.quote" by="source" inline>{{ shownQuote(c.quote) }}</POwn>
        </li>
      </ul>
    </div>

    <template v-else>
      <p class="lede">
        Your note stays private and unchanged. The run gets a copy, spoken by its chair<template v-if="chair && chair.role.toLowerCase() !== 'chair'"> ({{ chair.role }})</template>, which the panel reads on its next step.
      </p>
      <p v-if="run.status === 'loading' || run.status === 'idle'" class="pn-faint">Reading the run.</p>
      <p v-else-if="blocked" class="stop" role="status">{{ blocked }}</p>

      <template v-if="ready && chair">
        <fieldset class="field">
          <legend class="pn-label">Send as</legend>
          <div class="kinds" role="radiogroup" aria-label="Send as">
            <label v-for="k in SEND_KINDS" :key="k.id" class="kind" :class="{ on: kind === k.id }">
              <input v-model="kind" type="radio" name="send-kind" :value="k.id" />{{ k.label }}
            </label>
          </div>
          <p class="hint pn-faint">{{ kindHint }}</p>
        </fieldset>

        <fieldset v-if="kind === 'question'" class="field">
          <legend class="pn-label">Addressed to</legend>
          <p v-if="!panel.length" class="pn-faint hint">The run has no model participants to ask.</p>
          <label v-for="p in panel" :key="p.participantId" class="who">
            <input v-model="to" type="checkbox" :value="p.participantId" />
            <span>{{ p.role }}</span>
            <span v-if="p.model" class="model pn-mono pn-faint" :title="p.model">{{ p.model }}</span>
          </label>
        </fieldset>

        <section class="preview" aria-label="What the panel will read">
          <p class="pn-label">What the panel will read</p>
          <div class="entry pn-yours">
            <p class="said"><span class="pn-sign pn-sign--ink" aria-hidden="true" />Your words, spoken by the chair</p>
            <p class="line pn-mono">
              {{ chair.role }} · {{ kind }}<template v-if="addressed.length"> · to {{ addressed.map(roleOf).join(', ') }}</template> · #intervention
            </p>
            <p class="text">{{ shownText(note.body) }}</p>
            <ul v-if="outgoing.citations.length" class="cites" aria-label="Citations">
              <li v-for="c in outgoing.citations" :key="c.spanId">
                <span class="at pn-mono">cites {{ where(c.spanId) }}</span>
                <POwn by="source" inline>{{ shownQuote(c.quote) }}</POwn>
                <span class="by pn-faint">{{ c.by === 'quote' ? 'your quote' : 'the passage’s opening words' }}</span>
              </li>
            </ul>
            <p v-else class="pn-faint none">Cites nothing: the note is on the whole {{ noun() }} and carries no checked quote.</p>
          </div>
          <p class="fine pn-faint">
            The text arrives on one line and quotes past 120 characters are cut.
            <template v-if="quoteLost">Your quote was not found in the {{ noun() }}, so the passage’s opening words stand in for it.</template>
            <template v-if="outgoing.citations.length"> Each citation is checked against the {{ noun() }} as the event is recorded.</template>
            <template v-if="!outgoing.sure"> The server matches quotes a little more loosely than this preview, so it may cite your quote where this shows opening words.</template>
          </p>
        </section>
        <p class="final">
          <span class="pn-sign pn-sign--ink" aria-hidden="true" />
          <span>When you send it, the panel reads your {{ kind }} at its next step. It stays in the run’s record and cannot be unsent; sending again adds another copy.</span>
        </p>
      </template>
      <p v-if="error" class="err" role="alert">{{ error }}</p>
    </template>

    <template #footer>
      <template v-if="sent">
        <PButton variant="ghost" :to="{ name: 'run', params: { runId } }">Open the run</PButton>
        <PButton variant="primary" @click="open = false">Done</PButton>
      </template>
      <template v-else>
        <PButton variant="ghost" :disabled="busy" @click="open = false">Cancel</PButton>
        <PButton variant="primary" :disabled="!ready" :loading="busy" @click="confirm">Send {{ kind }}</PButton>
      </template>
    </template>
  </PDialog>
</template>

<style scoped>
.lede {
  margin: 0 0 var(--pn-space-3);
  font-size: var(--pn-text-md);
  line-height: 1.5;
}

/* The consequence of the act, said once, right above the button that does it. */
.final {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  margin: var(--pn-space-3) 0 0;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-radius: var(--pn-radius-md);
  background: var(--pn-ink-ground);
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

.stop {
  margin: 0;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-left: 2px solid var(--pn-warn);
  background: var(--pn-surface-muted);
}

.field {
  margin: 0 0 var(--pn-space-3);
  padding: 0;
  border: 0;
}

.field legend {
  margin-bottom: var(--pn-space-1);
}

.kinds {
  display: inline-flex;
  overflow: hidden;
  border: 1px solid var(--pn-ink-line);
  border-radius: var(--pn-radius-md);
}

.kind {
  display: inline-flex;
  align-items: center;
  padding: 4px var(--pn-space-3);
  cursor: pointer;
  font-size: var(--pn-text-sm);
}

.kind + .kind {
  border-left: 1px solid var(--pn-border);
}

.kind input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.kind.on {
  background: var(--pn-ink);
  color: var(--pn-surface);
}

.kind:has(input:focus-visible) {
  outline: 2px solid var(--pn-ink);
  outline-offset: 1px;
}

.hint {
  margin: var(--pn-space-1) 0 0;
  font-size: var(--pn-text-sm);
}

.who {
  display: grid;
  grid-template-columns: auto auto minmax(0, 1fr);
  align-items: baseline;
  gap: var(--pn-space-2);
  padding: 2px 0;
  font-size: var(--pn-text-sm);
}

.who .model {
  overflow: hidden;
  font-size: var(--pn-text-xs);
  text-align: right;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.preview {
  margin-top: var(--pn-space-4);
}

/* What goes in is yours, so the preview is ink: raised, with an ink rule. */
.entry {
  margin-top: var(--pn-space-1);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-3) calc(var(--pn-space-3) + 3px);
}

.entry::before {
  content: '';
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  border-radius: var(--pn-radius-md) 0 0 var(--pn-radius-md);
  background: var(--pn-ink);
}

.said {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 0 var(--pn-space-1);
  color: var(--pn-ink);
  font: 600 var(--pn-label-size) / 1.2 var(--pn-font);
}

.line {
  margin: 0 0 var(--pn-space-2);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.text {
  margin: 0;
  overflow-wrap: anywhere;
}

.cites {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  margin: var(--pn-space-2) 0 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-sm);
}

.at {
  margin-right: var(--pn-space-2);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
  white-space: nowrap;
}

.by {
  margin-left: var(--pn-space-2);
  font-size: var(--pn-text-xs);
}

.none,
.fine {
  margin: var(--pn-space-2) 0 0;
  font-size: var(--pn-text-sm);
}

.err {
  margin: var(--pn-space-3) 0 0;
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.done p {
  margin: 0;
  line-height: 1.5;
}
</style>
