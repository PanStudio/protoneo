<script setup lang="ts">
// A human chair's note, question or challenge, added to a running
// deliberation. It may target ledger events (the claims it disputes) and be
// addressed to participants, which makes it an open item for them on the
// protocol's next step. The server requires a human speaker in the run.
import { computed, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import EventRef from '../record/EventRef.vue'
import PSteer from '../ui/PSteer.vue'
import { interventionSpeakers, type InterventionDraft, type InterventionKind, type LedgerEntry, type Participant } from './adapters'
import type { Roster } from './display'

const props = withDefaults(
  defineProps<{
    participants: readonly Participant[]
    ledger: readonly LedgerEntry[]
    roster: Roster
    send: (draft: InterventionDraft) => Promise<unknown>
    enabled?: boolean
    /** Send is secondary, because the page already offers a primary move. */
    quiet?: boolean
  }>(),
  { enabled: false, quiet: false },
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
const aimed = computed(() => kind.value === 'challenge' || targets.value.length > 0 || addressedTo.value.length > 0)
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
  <section class="intervene" aria-labelledby="intervention-heading">
    <h2 id="intervention-heading" class="pn-eyebrow">Steer the panel</h2>
    <p v-if="!enabled" class="pn-muted">Interventions are turned off for this view.</p>
    <p v-else-if="!speakers.length" class="pn-muted">
      This run has no human chair, so it takes no interventions. A run accepts them when its spec includes a human seat.
    </p>
    <form v-else class="box" @submit.prevent="submit">
      <div class="kindrow">
        <div class="kinds" role="radiogroup" aria-label="Kind">
          <label v-for="k in KINDS" :key="k.id" :class="{ on: kind === k.id }">
            <input v-model="kind" type="radio" name="intervention-kind" :value="k.id" :disabled="sending" /> {{ k.label }}
          </label>
        </div>
        <p class="hint pn-faint">{{ kindHint }}</p>
      </div>
      <PSteer
        v-model="text"
        :label="`Your ${kind} for the panel`"
        placeholder="What the panel should hear"
        :send-label="sending ? 'Sending' : `Send ${kind}`"
        :disabled="sending"
        :quiet="quiet"
        @send="submit"
      >
        <template #extra>
          <label v-if="speakers.length > 1" class="as">
            <span>As</span>
            <select v-model="speakerId" :disabled="sending">
              <option v-for="p in speakers" :key="p.participantId" :value="p.participantId">{{ p.role }}</option>
            </select>
          </label>
          <span v-else class="as pn-faint">As {{ speakers[0]!.role }}</span>
        </template>
      </PSteer>

      <details class="aim" :open="aimed">
        <summary>
          Point it at events{{ addressable.length ? ' or seats' : '' }}
          <span class="pn-faint">{{ kind === 'challenge' ? '(a challenge needs one event)' : '(optional)' }}</span>
        </summary>
        <fieldset class="group" :disabled="sending">
          <legend>Events it answers</legend>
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
        </fieldset>
        <fieldset v-if="addressable.length" class="group to" :disabled="sending">
          <legend>Seats that must answer</legend>
          <label v-for="p in addressable" :key="p.participantId">
            <input v-model="addressedTo" type="checkbox" :value="p.participantId" />
            <span class="pn-dot" :style="{ background: roster.color(p.participantId) }" aria-hidden="true" />
            <span>{{ p.role }}</span>
          </label>
        </fieldset>
      </details>
      <p v-if="needsTarget && text.trim()" class="hint warn" role="status">A challenge targets at least one event. Pick it above, then send.</p>
      <p v-if="sent" class="pn-muted hint" role="status">Added to the ledger. The panel reads it on its next step.</p>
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
.intervene {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  min-width: 0;
}

.box {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.kindrow {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-3);
}

.kinds {
  display: inline-flex;
  border-radius: var(--pn-radius);
  box-shadow: inset 0 0 0 1px var(--pn-border);
}

.kinds label {
  position: relative;
  padding: 4px 12px;
  font-size: var(--pn-text-sm);
  text-align: center;
  cursor: pointer;
  color: var(--pn-text-muted);
}

.kinds label + label {
  border-left: 1px solid var(--pn-border);
}

.kinds label.on {
  color: var(--pn-on-ink);
  background: var(--pn-ink);
  font-weight: 600;
}

.kinds label:first-child {
  border-radius: var(--pn-radius) 0 0 var(--pn-radius);
}

.kinds label:last-child {
  border-radius: 0 var(--pn-radius) var(--pn-radius) 0;
}

.kinds input {
  position: absolute;
  opacity: 0;
  pointer-events: none;
}

.kinds label:has(input:focus-visible) {
  outline: 2px solid var(--pn-ink);
  outline-offset: 1px;
}

.as {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--pn-text-xs);
}

.hint {
  margin: 0;
  font-size: var(--pn-text-xs);
}

.warn {
  color: var(--pn-warn);
}

.aim summary {
  cursor: pointer;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.aim[open] summary {
  margin-bottom: var(--pn-space-2);
}

.group {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0 0 var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-3);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
  min-width: 0;
}

.group legend {
  padding: 0 4px;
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
  border-radius: var(--pn-radius);
  font-size: var(--pn-text-sm);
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
  font-size: var(--pn-text-sm);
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
  font-size: var(--pn-text-sm);
}

.to label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.failure p,
.failure li {
  font-size: var(--pn-text-sm);
}

.failure ul {
  margin: 4px 0 0;
  padding-left: 1.2em;
}
</style>
