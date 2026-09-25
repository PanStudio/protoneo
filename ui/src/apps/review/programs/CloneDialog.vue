<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PDialog from '../../../kernel/ui/PDialog.vue'
import PField from '../../../kernel/ui/PField.vue'
import { useProgramsStore, slugId, type Program } from './store'

const props = defineProps<{ from: Program }>()
const emit = defineEmits<{ close: [] }>()
const programs = useProgramsStore()
const router = useRouter()
const open = ref(true)
const name = ref(`${props.from.name} (copy)`)
const saving = ref(false)
const error = ref<string | null>(null)
const id = computed(() => slugId(name.value, programs.all.map((p) => p.program_id)))

async function submit(): Promise<void> {
  saving.value = true
  error.value = null
  try {
    const p = await programs.clone(props.from.program_id, id.value, name.value.trim())
    await programs.list()
    open.value = false
    emit('close')
    void router.push({ name: 'review-program', params: { programId: p.program_id }, query: { edit: '1' } })
  } catch (cause) {
    error.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <PDialog v-model:open="open" :title="`Clone ${from.name}`" @update:open="(v) => !v && emit('close')">
    <form id="clone-form" class="form" @submit.prevent="submit">
      <PField v-slot="{ id: fid }" label="Name" :hint="`Program id: ${id}`" :error="error">
        <input :id="fid" v-model="name" class="pn-input" required maxlength="120" />
      </PField>
      <p class="pn-muted note">The copy keeps the criteria, panel, protocol and privacy setting. You can change any of them next.</p>
    </form>
    <template #footer>
      <PButton @click="open = false">Cancel</PButton>
      <PButton variant="primary" type="submit" form="clone-form" :loading="saving" :disabled="!name.trim()">Clone</PButton>
    </template>
  </PDialog>
</template>

<style scoped>
.form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.note {
  font-size: var(--pn-text-sm);
}
</style>
