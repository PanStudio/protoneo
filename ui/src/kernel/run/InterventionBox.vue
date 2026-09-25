<script setup lang="ts">
// A human note injected into a running deliberation, optionally addressed to
// specific participants. Off unless the embedding view enables it.
import { computed, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import type { Participant } from './adapters'

const props = withDefaults(
  defineProps<{
    participants: readonly Participant[]
    send: (text: string, addressedTo: string[]) => Promise<void>
    enabled?: boolean
  }>(),
  { enabled: false },
)

const text = ref('')
const addressedTo = ref<string[]>([])
const sending = ref(false)
const sent = ref(false)
const failure = shallowRef<{ message: string; detail: string } | null>(null)

const canSend = computed(() => props.enabled && !sending.value && text.value.trim().length > 0)

function describe(cause: unknown): { message: string; detail: string } {
  if (!(cause instanceof ApiError)) return { message: 'The intervention could not be sent.', detail: String(cause) }
  const unsupported = cause.status === 404 || cause.status === 405 || cause.status === 501
  return {
    message: unsupported ? 'This server does not accept interventions yet.' : `The server refused the intervention (${cause.status}).`,
    detail: cause.detail ?? cause.problem.title,
  }
}

async function submit(): Promise<void> {
  if (!canSend.value) return
  sending.value = true
  sent.value = false
  failure.value = null
  try {
    await props.send(text.value.trim(), [...addressedTo.value])
    text.value = ''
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
  <section class="pn-panel" aria-labelledby="intervention-heading">
    <h2 id="intervention-heading">Intervene</h2>
    <p v-if="!enabled" class="pn-muted">Interventions are turned off for this view.</p>
    <form v-else class="box" @submit.prevent="submit">
      <textarea
        v-model="text"
        class="pn-input"
        rows="3"
        placeholder="A note for the panel, for example a point to address next"
        aria-label="Intervention text"
        :disabled="sending"
      />
      <fieldset v-if="participants.length > 0" class="to" :disabled="sending">
        <legend>Address to (optional)</legend>
        <label v-for="p in participants" :key="p.participantId">
          <input v-model="addressedTo" type="checkbox" :value="p.participantId" /> {{ p.role }}
        </label>
      </fieldset>
      <div class="actions">
        <button type="submit" class="pn-btn" data-variant="primary" :disabled="!canSend">
          {{ sending ? 'Sending' : 'Send' }}
        </button>
        <span v-if="sent" class="pn-muted">Sent.</span>
      </div>
      <div v-if="failure" class="failure" role="alert">
        <p class="pn-error">{{ failure.message }}</p>
        <p v-if="failure.detail" class="pn-muted">{{ failure.detail }}</p>
      </div>
    </form>
  </section>
</template>

<style scoped>
.box {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

textarea {
  resize: vertical;
}

.to {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3);
  margin: 0;
  padding: var(--pn-space-2);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
  font-size: 13px;
}

.to legend {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.actions {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
}

.failure p {
  font-size: 13px;
}
</style>
