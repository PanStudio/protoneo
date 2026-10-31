<script setup lang="ts">
// Response form for a human turn, generated from the turn's response
// contract (JSON Schema). Emits the validated payload; the caller submits it.
// Violations the server returns are shown next to the fields they name and
// clear as the user edits those fields; the input is never reset by a refusal.
import { computed, ref, shallowRef, watch } from 'vue'
import { compileSchema, initialValue, placeServerErrors, toPayload, validate, valueAt, type FormErrors, type JsonSchema } from './schemaForm'
import SchemaField from './SchemaField.vue'

const props = withDefaults(
  defineProps<{ schema: JsonSchema; title?: string; submitting?: boolean; error?: string | null; serverErrors?: readonly string[] }>(),
  { title: 'Your response', submitting: false, error: null, serverErrors: () => [] },
)
const emit = defineEmits<{ submit: [payload: Record<string, unknown>] }>()

const spec = computed(() => compileSchema(props.schema))
const value = ref<unknown>(initialValue(spec.value))
const errors = shallowRef<FormErrors>({})
const server = shallowRef<FormErrors>({})
const serverOther = shallowRef<string[]>([])
const attempted = ref(false)
// Field values as they were when the server answered, to notice edits.
let answered: Record<string, string> = {}

watch(spec, (next) => {
  value.value = initialValue(next)
  errors.value = {}
  server.value = {}
  serverOther.value = []
  attempted.value = false
})

watch(
  () => props.serverErrors,
  (list) => {
    const placed = placeServerErrors(spec.value, value.value, list)
    server.value = placed.fields
    serverOther.value = placed.other
    answered = Object.fromEntries(Object.keys(placed.fields).map((p) => [p, JSON.stringify(valueAt(value.value, p))]))
  },
)

// After the first submit attempt, errors update as the user edits.
watch(
  value,
  (next) => {
    if (attempted.value) errors.value = validate(spec.value, next)
    const kept = Object.entries(server.value).filter(([p]) => JSON.stringify(valueAt(next, p)) === answered[p])
    if (kept.length !== Object.keys(server.value).length) server.value = Object.fromEntries(kept)
  },
  { deep: true },
)

const shown = computed<FormErrors>(() => ({ ...server.value, ...errors.value }))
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
    <SchemaField v-model="value" :spec="spec" :errors="shown" :disabled="submitting" />
    <p v-if="attempted && errorCount > 0" class="pn-error" role="alert">
      {{ errorCount === 1 ? 'One field needs attention.' : `${errorCount} fields need attention.` }}
    </p>
    <div v-if="error" class="refused" role="alert">
      <p class="pn-error">{{ error }}</p>
      <ul v-if="serverOther.length">
        <li v-for="(e, i) in serverOther" :key="i">{{ e }}</li>
      </ul>
    </div>
    <div class="actions">
      <button type="submit" class="pn-btn" data-variant="primary" :disabled="submitting">
        {{ submitting ? 'Sending' : 'Submit response' }}
      </button>
    </div>
  </form>
</template>

<style scoped>
.human-form {
  max-width: 820px;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

h3 {
  font-size: 14px;
}

.refused ul {
  margin: 4px 0 0;
  padding-left: 1.2em;
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
}

.actions {
  display: flex;
  gap: var(--pn-space-2);
}
</style>
