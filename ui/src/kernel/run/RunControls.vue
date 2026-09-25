<script setup lang="ts">
// Start, pause, resume and cancel. Cancel asks for a second click.
import { computed, ref } from 'vue'
import type { RunAction } from '../stores/run'
import { TERMINAL_RUN_STATUSES } from './adapters'

const props = defineProps<{ status: string | null; pending: RunAction | null }>()
const emit = defineEmits<{ action: [action: RunAction] }>()

const confirming = ref(false)
const terminal = computed(() => props.status !== null && TERMINAL_RUN_STATUSES.has(props.status))
const busy = computed(() => props.pending !== null)

function cancel(): void {
  if (!confirming.value) {
    confirming.value = true
    return
  }
  confirming.value = false
  emit('action', 'cancel')
}
</script>

<template>
  <div v-if="!terminal && status !== null" class="controls" role="group" aria-label="Run controls">
    <button v-if="status === 'created'" type="button" class="pn-btn" data-variant="primary" :disabled="busy" @click="emit('action', 'start')">
      {{ pending === 'start' ? 'Starting' : 'Start' }}
    </button>
    <button
      v-if="status === 'running' || status === 'queued' || status === 'awaiting_human'"
      type="button"
      class="pn-btn"
      :disabled="busy"
      @click="emit('action', 'pause')"
    >
      {{ pending === 'pause' ? 'Pausing' : 'Pause' }}
    </button>
    <button v-if="status === 'paused'" type="button" class="pn-btn" data-variant="primary" :disabled="busy" @click="emit('action', 'resume')">
      {{ pending === 'resume' ? 'Resuming' : 'Resume' }}
    </button>
    <button type="button" class="pn-btn" data-variant="danger" :disabled="busy" @click="cancel" @blur="confirming = false">
      {{ pending === 'cancel' ? 'Cancelling' : confirming ? 'Confirm cancel' : 'Cancel run' }}
    </button>
  </div>
</template>

<style scoped>
.controls {
  display: flex;
  gap: var(--pn-space-2);
}
</style>
