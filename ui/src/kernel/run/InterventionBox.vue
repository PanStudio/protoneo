<script setup lang="ts">
// A human chair's note, question or challenge, added to a running
// deliberation. It may target ledger events (the claims it disputes) and be
// addressed to participants, which makes it an open item for them on the
// protocol's next step. The server requires a human speaker in the run.
import { computed, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import EventRef from '../record/EventRef.vue'
import { interventionSpeakers, type InterventionDraft, type InterventionKind, type LedgerEntry, type Participant } from './adapters'
import type { Roster } from './display'

const props = withDefaults(
  defineProps<{
    participants: readonly Participant[]
    ledger: readonly LedgerEntry[]
    roster: Roster
    send: (draft: InterventionDraft) => Promise<unknown>
    enabled?: boolean
  }>(),
  { enabled: false },
)

const KINDS: { id: InterventionKind; label: string; hint: string }[] = [
  { id: 'note', label: 'Note', hint: 'Context the panel should read on its next step.' },
  { id: 'question', label: 'Question', hint: 'Addressed participants must answer it.' },
  { id: 'challenge', label: 'Challenge', hint: 'Disputes the events it targets; addressed participants must respond.' },
]

const speakers = computed(() => interventionSpeakers(props.participants))
// Humans answer through their own turns and the clerk only transcribes, so
// neither is offered as an addressee.
const addressable = computed(() => props.participants.filter((p) => p.kind !== 'human' && !p.capabilities.includes('clerk')))
const speaker = ref('')
const speakerId = computed({
  get: () => speaker.value || speakers.value[0]?.participantId || '',
  set: (id: string) => (speaker.value = id),
})
const kind = ref<InterventionKind>('note')
const text = ref('')
const targets = ref<string[]>([])
const addressedTo = ref<string[]>([])
const query = ref('')
const sending = ref(false)
const sent = ref(false)
const failure = shallowRef<{ message: string; details: string[] } | null>(null)

const candidates = computed(() => {
  const q = query.value.trim().toLowerCase()
  const pool = props.ledger.filter((e) => !targets.value.includes(e.eventId))
  const hits = q ? pool.filter((e) => e.eventId === q || e.text.toLowerCase().includes(q) || e.kind === q) : pool
  return hits.slice(-8).reverse()
})
const kindHint = computed(() => KINDS.find((k) => k.id === kind.value)!.hint)
const needsTarget = computed(() => kind.value === 'challenge' && targets.value.length === 0)
const canSend = computed(() => props.enabled && !sending.value && !!speakerId.value && text.value.trim().length > 0 && !needsTarget.value)

function clip(s: string, n = 70): string {
  return s.length > n ? `${s.slice(0, n - 1)}…` : s
}

function describe(cause: unknown): { message: string; details: string[] } {
  if (!(cause instanceof ApiError)) return { message: 'The intervention could not be sent.', details: [String(cause)] }
  const errors = Array.isArray(cause.problem.errors) ? cause.problem.errors.map(String) : []
  return { message: cause.detail ?? `The server refused the intervention (${cause.status}).`, details: errors }
}

async function submit(): Promise<void> {
  if (!canSend.value) return
  sending.value = true
  sent.value = false
  failure.value = null
  try {
    await props.send({
      text: text.value.trim(),
      kind: kind.value,
      targets: [...targets.value],
      addressedTo: [...addressedTo.value],
      participantId: speakerId.value,
    })
    text.value = ''
    targets.value = []
    addressedTo.value = []
    sent.value = true
  } catch (cause) {
    failure.value = describe(cause)
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <section class="pn-panel pn-own--you" aria-labelledby="intervention-heading">
    <h2 id="intervention-heading">Intervene</h2>
    <p v-if="!enabled" class="pn-muted">Interventions are turned off for this view.</p>
    <p v-else-if="!speakers.length" class="pn-muted">
      This run has no human chair, so it takes no interventions. A run accepts them when its spec includes a human seat.
    </p>
    <form v-else class="box" @submit.prevent="submit">
      <div class="row">
        <label v-if="speakers.length > 1" class="lbl">
          Speaking as
          <select v-model="speakerId" class="pn-input" :disabled="sending">
            <option v-for="p in speakers" :key="p.participantId" :value="p.participantId">{{ p.role }}</option>
          </select>
        </label>
        <span v-else class="pn-faint">Yours · speaking as {{ speakers[0]!.role }}</span>
      </div>
      <div class="kinds" role="radiogroup" aria-label="Kind">
        <label v-for="k in KINDS" :key="k.id" :class="{ on: kind === k.id }">
          <input v-model="kind" type="radio" name="intervention-kind" :value="k.id" :disabled="sending" /> {{ k.label }}
        </label>
      </div>
      <p class="pn-faint hint">{{ kindHint }}</p>
      <textarea v-model="text" class="pn-input" rows="3" aria-label="Intervention text" :disabled="sending" placeholder="What the panel should hear" />

      <fieldset class="group" :disabled="sending">
        <legend>Targets{{ kind === 'challenge' ? '' : ' (optional)' }}</legend>
        <div v-if="targets.length" class="chips">
          <span v-for="id in targets" :key="id" class="chip">
            <EventRef :ids="[id]" :label="id" />
            <button type="button" class="x" :aria-label="`Remove ${id}`" @click="targets = targets.filter((t) => t !== id)">×</button>
          </span>
        </div>
        <input v-model="query" class="pn-input" type="search" placeholder="Find an event by id, kind or text" aria-label="Find an event to target" />
        <ul class="picks">
          <li v-for="e in candidates" :key="e.eventId">
            <button type="button" class="pick" @click="targets = [...targets, e.eventId]">
              <span class="pn-mono">{{ e.eventId }}</span>
              <span class="pn-dot" :style="{ background: roster.color(e.speaker) }" aria-hidden="true" />
              <b>{{ roster.short(e.speaker) }}</b>
              <span class="pn-faint">{{ e.kind }}</span>
              <span class="t">{{ clip(e.text) }}</span>
            </button>
          </li>
          <li v-if="!candidates.length" class="pn-faint">No events match.</li>
        </ul>
        <p v-if="needsTarget" class="pn-faint hint">A challenge targets at least one event.</p>
      </fieldset>

      <fieldset v-if="addressable.length" class="group to" :disabled="sending">
        <legend>Address to (optional)</legend>
        <label v-for="p in addressable" :key="p.participantId">
          <input v-model="addressedTo" type="checkbox" :value="p.participantId" />
          <span class="pn-dot" :style="{ background: roster.color(p.participantId) }" aria-hidden="true" />
          <span>{{ p.role }}</span>
        </label>
      </fieldset>

      <div class="actions">
        <button type="submit" class="pn-btn" data-variant="primary" :disabled="!canSend">{{ sending ? 'Sending' : `Send ${kind}` }}</button>
        <span v-if="sent" class="pn-muted">Added to the ledger.</span>
      </div>
      <div v-if="failure" class="failure" role="alert">
        <p class="pn-error">{{ failure.message }}</p>
        <ul v-if="failure.details.length">
          <li v-for="(d, i) in failure.details" :key="i">{{ d }}</li>
        </ul>
      </div>
    </form>
  </section>
</template>

<style scoped>
.box {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.lbl {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.lbl .pn-input {
  width: auto;
}

.row {
  font-size: 13px;
}

.kinds {
  display: flex;
  border: 1px solid var(--pn-border);
}

.kinds label {
  flex: 1;
  padding: 6px 8px;
  font-size: 13px;
  text-align: center;
  cursor: pointer;
}

.kinds label + label {
  border-left: 1px solid var(--pn-border);
}

.kinds label.on {
  background: var(--pn-accent-soft);
  color: var(--pn-accent);
  font-weight: 600;
}

.kinds input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.kinds label:has(input:focus-visible) {
  outline: 2px solid var(--pn-accent);
  outline-offset: -2px;
}

.hint {
  font-size: var(--pn-text-xs);
  margin: 0;
}

textarea {
  resize: vertical;
}

.group {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0;
  padding: 8px;
  border: 1px solid var(--pn-border);
  min-width: 0;
}

.group legend {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 0 2px 0 6px;
  border: 1px solid var(--pn-border-strong);
  font-size: 13px;
}

.x {
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  cursor: pointer;
  font-size: 14px;
  padding: 0 4px;
}

.picks {
  list-style: none;
  margin: 0;
  padding: 0;
  max-height: 200px;
  overflow: auto;
  font-size: 13px;
}

.pick {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  padding: 4px 2px;
  border: 0;
  border-bottom: 1px solid var(--pn-border);
  background: none;
  color: var(--pn-text);
  text-align: left;
  cursor: pointer;
  font: inherit;
}

.pick:hover {
  background: var(--pn-surface-muted);
}

.pick .t {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.to {
  flex-direction: row;
  flex-wrap: wrap;
  gap: 6px 14px;
  font-size: 13px;
}

.to label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.failure p,
.failure li {
  font-size: 13px;
}

.failure ul {
  margin: 4px 0 0;
  padding-left: 1.2em;
}
</style>
