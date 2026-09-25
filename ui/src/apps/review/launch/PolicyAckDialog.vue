<script setup lang="ts">
// P-04: the venue-policy warning a reviewer acknowledges before launch. A
// venue program on cloud models needs a second, cloud acknowledgment. The
// acknowledgment is stored on the job and printed in the report provenance.
import { computed, ref } from 'vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PDialog from '../../../kernel/ui/PDialog.vue'
import type { PolicyAck, PolicyWarning } from '../api'

const props = defineProps<{ warning: PolicyWarning; cloud: boolean }>()
const emit = defineEmits<{ confirm: [ack: PolicyAck]; cancel: [] }>()

const open = ref(true)
const read = ref(false)
const cloudOk = ref(false)
const ready = computed(() => read.value && (!props.cloud || cloudOk.value))

function confirm(): void {
  if (!ready.value) return
  emit('confirm', { acknowledged_at: new Date().toISOString(), text_version: props.warning.textVersion, cloud_ack: props.cloud && cloudOk.value })
}
</script>

<template>
  <PDialog v-model:open="open" title="Check your venue's policy" width="560px" @update:open="(v) => !v && emit('cancel')">
    <div class="body">
      <p class="text">{{ warning.text }}</p>
      <label class="pn-check"><input v-model="read" type="checkbox" />I have read this and checked the policy that applies to me.</label>
      <template v-if="cloud">
        <p class="text cloud">{{ warning.cloudText }}</p>
        <label class="pn-check"><input v-model="cloudOk" type="checkbox" />I accept that the submission text goes to a cloud model.</label>
      </template>
      <p class="pn-faint version">Notice version {{ warning.textVersion }}. Your acknowledgment is stored with this review and printed in its report.</p>
    </div>
    <template #footer>
      <PButton @click="emit('cancel')">Cancel</PButton>
      <PButton variant="primary" :disabled="!ready" @click="confirm">Acknowledge and start</PButton>
    </template>
  </PDialog>
</template>

<style scoped>
.body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.text {
  font-family: var(--pn-font-read);
  font-size: var(--pn-read-size);
  line-height: 1.55;
}

.cloud {
  padding-top: 12px;
  border-top: 1px solid var(--pn-border);
}

.version {
  font-size: var(--pn-text-xs);
}
</style>
