<script setup lang="ts">
// A draft import: launch is blocked until a person confirms the program. The
// dialog says what confirming means, because the confirmation is the human
// decision that the criteria match the venue's form.
import { ref } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PDialog from '../../../kernel/ui/PDialog.vue'
import PIcon from '../../../kernel/ui/PIcon.vue'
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
  <div class="banner" role="status">
    <PIcon name="lock" :size="20" class="icon" />
    <div class="text">
      <p class="t">Draft. No review can start with this program until someone confirms it.</p>
      <p class="pn-muted">
        A model drafted these criteria from the venue's form. Check each one against the quotes under <a href="#evidence">Evidence from the form</a>, edit what is wrong, then confirm.
        <template v-if="missing"> {{ missing }} {{ missing === 1 ? 'criterion has' : 'criteria have' }} no supporting quote.</template>
      </p>
    </div>
    <PButton variant="primary" icon="check" :disabled="editing" :title="editing ? 'Save or cancel your edits first' : undefined" @click="open = true">Confirm program</PButton>
  </div>
  <PDialog v-model:open="open" title="Confirm this program" width="560px">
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
    <template #footer>
      <PButton @click="open = false">Cancel</PButton>
      <PButton variant="primary" icon="check" :loading="busy" @click="confirm">I checked it, confirm</PButton>
    </template>
  </PDialog>
</template>

<style scoped>
.banner {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  gap: 14px;
  align-items: center;
  padding: 16px 20px;
  border: 1px solid var(--pn-warn);
  border-left-width: 4px;
  background: var(--pn-warn-soft);
}

.icon {
  color: var(--pn-warn);
}

.text {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
}

.t {
  font-size: var(--pn-text-md);
  font-weight: 600;
}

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
  font-size: var(--pn-text-sm);
}

.warn {
  border: 1px solid var(--pn-warn);
  background: var(--pn-warn-soft);
  color: var(--pn-warn);
}

.bad {
  border: 1px solid var(--pn-danger);
  color: var(--pn-danger);
}

@media (max-width: 700px) {
  .banner {
    grid-template-columns: auto minmax(0, 1fr);
  }

  .banner > :last-child {
    grid-column: 1 / -1;
  }
}
</style>
