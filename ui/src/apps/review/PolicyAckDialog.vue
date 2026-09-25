<script setup lang="ts">
// P-04: the venue-policy warning a reviewer acknowledges before launch. A
// venue program on cloud models needs a second, cloud acknowledgment.
import { computed, onMounted, ref } from 'vue'
import type { PolicyAck, PolicyWarning } from './api'

const props = defineProps<{ warning: PolicyWarning; cloud: boolean }>()
const emit = defineEmits<{ confirm: [ack: PolicyAck]; cancel: [] }>()

const read = ref(false)
const cloudOk = ref(false)
const dialog = ref<HTMLDialogElement | null>(null)
const ready = computed(() => read.value && (!props.cloud || cloudOk.value))

onMounted(() => dialog.value?.showModal?.())

function confirm(): void {
  if (!ready.value) return
  emit('confirm', { acknowledged_at: new Date().toISOString(), text_version: props.warning.textVersion, cloud_ack: props.cloud && cloudOk.value })
}
</script>

<template>
  <dialog ref="dialog" class="dialog" aria-labelledby="ack-title" @cancel.prevent="emit('cancel')">
    <h2 id="ack-title">Check your venue's policy</h2>
    <p class="text">{{ warning.text }}</p>
    <label class="check"><input v-model="read" type="checkbox" /> I have read this and checked the policy that applies to me.</label>
    <template v-if="cloud">
      <p class="text">{{ warning.cloudText }}</p>
      <label class="check"><input v-model="cloudOk" type="checkbox" /> I accept that the text goes to a cloud model.</label>
    </template>
    <p class="version">Warning version {{ warning.textVersion }}. Your acknowledgment is stored with this review.</p>
    <div class="actions">
      <button type="button" class="pn-btn" @click="emit('cancel')">Cancel</button>
      <button type="button" class="pn-btn" data-variant="primary" :disabled="!ready" @click="confirm">Acknowledge and launch</button>
    </div>
  </dialog>
</template>

<style scoped>
.dialog {
  max-width: 560px;
  border: 1px solid var(--pn-border-strong);
  border-radius: var(--pn-radius);
  padding: var(--pn-space-5);
}

.dialog[open] {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.dialog::backdrop {
  background: rgba(0, 0, 0, 0.3);
}

h2 {
  font-size: 16px;
}

.text {
  margin: 0;
  white-space: pre-wrap;
}

.check {
  display: flex;
  gap: var(--pn-space-2);
  align-items: flex-start;
  font-weight: 500;
}

.version {
  margin: 0;
  font-size: 12px;
  color: var(--pn-text-muted);
}

.actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--pn-space-2);
}
</style>
