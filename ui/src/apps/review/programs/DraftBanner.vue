<script setup lang="ts">
// A draft import: launch is blocked until a person confirms the program. It is
// the one decision this page asks of you, so it is the page's ink bar; the
// dialog says what confirming means, because the confirmation is the human
// decision that the criteria match the venue's form.
import { ref } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PDialog from '../../../kernel/ui/PDialog.vue'
import PDecision from '../../../kernel/ui/PDecision.vue'
import { useProgramsStore, type Program } from './store'

const props = defineProps<{ program: Program; editing: boolean; missing: number }>()
const emit = defineEmits<{ confirmed: [program: Program] }>()
const programs = useProgramsStore()
const open = ref(false)
const busy = ref(false)
const error = ref<string | null>(null)

async function confirm(): Promise<void> {
  busy.value = true
  error.value = null
  try {
    emit('confirmed', await programs.confirm(props.program.program_id))
    open.value = false
  } catch (cause) {
    error.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PDecision :state="editing ? 'blocked' : 'waiting'" :eyebrow="editing ? 'Save your edits first' : undefined" title="Check the draft, then confirm the program">
    <p>
      A model drafted these criteria from the venue's form. Check each one against its quotes under <a href="#evidence">Evidence from the form</a>, edit what is wrong, then confirm. Reviews cannot use the program until you do.
      <template v-if="missing"> {{ missing }} {{ missing === 1 ? 'criterion has' : 'criteria have' }} no supporting quote.</template>
    </p>
    <template #primary>
      <PButton :variant="editing ? 'secondary' : 'primary'" icon="check" :disabled="editing" :title="editing ? 'Save or cancel your edits first' : undefined" @click="open = true">Confirm program</PButton>
    </template>
  </PDecision>
  <PDialog v-model:open="open" title="Confirm this program" width="560px" primary="Confirm program" :busy="busy" @confirm="confirm">
    <div class="body">
      <p>Confirming records that a person checked this draft. After you confirm:</p>
      <ul>
        <li>Reviews can start with this program, and anyone on this server can choose it.</li>
        <li>The criteria, scales and review form mapping are used as they are now. You can still edit them later.</li>
        <li>The import evidence stays on the program page for later checks.</li>
      </ul>
      <p v-if="missing" class="warn">{{ missing }} {{ missing === 1 ? 'criterion has' : 'criteria have' }} no quote from the form. Make sure {{ missing === 1 ? 'it is' : 'they are' }} right before you confirm.</p>
      <p v-if="error" class="bad" role="alert">{{ error }}</p>
    </div>
  </PDialog>
</template>

<style scoped>
.body {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

ul {
  margin: 0;
  padding-left: 20px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.warn,
.bad {
  padding: 8px 12px;
  border-radius: var(--pn-radius);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.warn {
  background: var(--pn-warn-soft);
}

.bad {
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
}
</style>
