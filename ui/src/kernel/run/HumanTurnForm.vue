<script setup lang="ts">
// Response form for a human turn, generated from the turn's response
// contract (JSON Schema). Emits the validated payload; the caller submits it.
import { computed, ref, shallowRef, watch } from 'vue'
import { compileSchema, initialValue, toPayload, validate, type FormErrors, type JsonSchema } from './schemaForm'
import SchemaField from './SchemaField.vue'

const props = withDefaults(
  defineProps<{ schema: JsonSchema; title?: string; submitting?: boolean; error?: string | null }>(),
  { title: 'Your response', submitting: false, error: null },
)
const emit = defineEmits<{ submit: [payload: Record<string, unknown>] }>()

const spec = computed(() => compileSchema(props.schema))
const value = ref<unknown>(initialValue(spec.value))
const errors = shallowRef<FormErrors>({})
const attempted = ref(false)

watch(spec, (next) => {
  value.value = initialValue(next)
  errors.value = {}
  attempted.value = false
})

// After the first submit attempt, errors update as the user edits.
watch(value, (next) => {
  if (attempted.value) errors.value = validate(spec.value, next)
})

const errorCount = computed(() => Object.keys(errors.value).length)

function submit(): void {
  attempted.value = true
  errors.value = validate(spec.value, value.value)
  if (errorCount.value > 0) return
  const payload = toPayload(spec.value, value.value)
  // A root schema that is not an object still submits as a named field.
  emit('submit', spec.value.kind === 'object' ? (payload as Record<string, unknown>) : { value: payload })
}
</script>

<template>
  <form class="human-form" novalidate @submit.prevent="submit">
    <h3>{{ title }}</h3>
    <SchemaField v-model="value" :spec="spec" :errors="errors" :disabled="submitting" />
    <p v-if="attempted && errorCount > 0" class="pn-error" role="alert">
      {{ errorCount === 1 ? 'One field needs attention.' : `${errorCount} fields need attention.` }}
    </p>
    <p v-if="error" class="pn-error" role="alert">{{ error }}</p>
    <div class="actions">
      <button type="submit" class="pn-btn" data-variant="primary" :disabled="submitting">
        {{ submitting ? 'Sending' : 'Submit response' }}
      </button>
    </div>
  </form>
</template>

<style scoped>
.human-form {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

h3 {
  font-size: 14px;
}

.actions {
  display: flex;
  gap: var(--pn-space-2);
}
</style>
