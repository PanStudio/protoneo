<script setup lang="ts">
// One field of a JSON Schema form. Objects and arrays render their children
// with this same component.
import { computed } from 'vue'
import { initialValue, type FieldSpec, type FormErrors } from './schemaForm'

defineOptions({ name: 'SchemaField' })

const props = withDefaults(
  defineProps<{ spec: FieldSpec; modelValue: unknown; path?: string; errors: FormErrors; disabled?: boolean }>(),
  { path: '', disabled: false },
)
const emit = defineEmits<{ 'update:modelValue': [value: unknown] }>()

const id = computed(() => `sf-${props.path || 'root'}`.replace(/[^A-Za-z0-9_-]/g, '-'))
const error = computed(() => props.errors[props.path] ?? '')
const record = computed(() => (props.modelValue ?? {}) as Record<string, unknown>)
const items = computed(() => (Array.isArray(props.modelValue) ? props.modelValue : []))
const canAdd = computed(() => props.spec.maxItems === null || items.value.length < props.spec.maxItems)

function child(key: string | number): string {
  return props.path ? `${props.path}.${key}` : String(key)
}

function setKey(key: string, value: unknown): void {
  emit('update:modelValue', { ...record.value, [key]: value })
}

function setItem(index: number, value: unknown): void {
  emit('update:modelValue', items.value.map((item, i) => (i === index ? value : item)))
}

function addItem(): void {
  emit('update:modelValue', [...items.value, initialValue(props.spec.item!)])
}

function removeItem(index: number): void {
  emit('update:modelValue', items.value.filter((_, i) => i !== index))
}

function onNumber(event: Event): void {
  const raw = (event.target as HTMLInputElement).value
  emit('update:modelValue', raw === '' ? null : Number(raw))
}

function onText(event: Event): void {
  emit('update:modelValue', (event.target as HTMLInputElement | HTMLTextAreaElement).value)
}

function onEnum(event: Event): void {
  const index = Number((event.target as HTMLSelectElement).value)
  emit('update:modelValue', index >= 0 ? props.spec.options[index] : null)
}
</script>

<template>
  <fieldset v-if="spec.kind === 'object'" class="group" :class="{ root: !path }" :disabled="disabled">
    <legend v-if="path && spec.label">{{ spec.label }}</legend>
    <p v-if="spec.description" class="hint">{{ spec.description }}</p>
    <SchemaField
      v-for="field in spec.fields"
      :key="field.key"
      :spec="field"
      :model-value="record[field.key]"
      :path="child(field.key)"
      :errors="errors"
      :disabled="disabled"
      @update:model-value="setKey(field.key, $event)"
    />
  </fieldset>

  <fieldset v-else-if="spec.kind === 'array'" class="group" :disabled="disabled">
    <legend>{{ spec.label }}<span v-if="spec.required && spec.minItems" class="req" aria-hidden="true">*</span></legend>
    <p v-if="spec.description" class="hint">{{ spec.description }}</p>
    <div v-for="(item, i) in items" :key="i" class="item">
      <SchemaField
        :spec="{ ...spec.item!, label: spec.item!.label || `Item ${i + 1}` }"
        :model-value="item"
        :path="child(i)"
        :errors="errors"
        :disabled="disabled"
        @update:model-value="setItem(i, $event)"
      />
      <button type="button" class="pn-btn remove" :aria-label="`Remove item ${i + 1}`" @click="removeItem(i)">Remove</button>
    </div>
    <button v-if="canAdd" type="button" class="pn-btn add" @click="addItem">Add item</button>
    <p v-if="error" class="pn-error msg" role="alert">{{ error }}</p>
  </fieldset>

  <div v-else class="field">
    <label v-if="spec.kind !== 'boolean'" :for="id">
      {{ spec.label }}<span v-if="spec.required" class="req" aria-hidden="true">*</span>
    </label>
    <p v-if="spec.description" class="hint">{{ spec.description }}</p>

    <label v-if="spec.kind === 'boolean'" class="check">
      <input
        :id="id"
        type="checkbox"
        :checked="modelValue === true"
        :disabled="disabled"
        @change="emit('update:modelValue', ($event.target as HTMLInputElement).checked)"
      />
      {{ spec.label }}
    </label>
    <select
      v-else-if="spec.kind === 'enum'"
      :id="id"
      class="pn-input"
      :value="spec.options.indexOf(modelValue as string)"
      :disabled="disabled"
      :aria-invalid="!!error"
      @change="onEnum"
    >
      <option :value="-1">Choose</option>
      <option v-for="(option, i) in spec.options" :key="i" :value="i">{{ option }}</option>
    </select>
    <input
      v-else-if="spec.kind === 'number' || spec.kind === 'integer'"
      :id="id"
      class="pn-input"
      type="number"
      :step="spec.kind === 'integer' ? 1 : 'any'"
      :min="spec.minimum ?? undefined"
      :max="spec.maximum ?? undefined"
      :value="modelValue ?? ''"
      :disabled="disabled"
      :aria-invalid="!!error"
      @input="onNumber"
    />
    <input
      v-else-if="spec.kind === 'string'"
      :id="id"
      class="pn-input"
      type="text"
      :value="modelValue ?? ''"
      :disabled="disabled"
      :aria-invalid="!!error"
      @input="onText"
    />
    <textarea
      v-else
      :id="id"
      class="pn-input"
      :class="{ mono: spec.kind === 'json' }"
      :rows="spec.kind === 'json' ? 4 : 3"
      :value="(modelValue as string) ?? ''"
      :disabled="disabled"
      :aria-invalid="!!error"
      @input="onText"
    />
    <p v-if="error" class="pn-error msg" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.group {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  margin: 0;
  padding: var(--pn-space-3);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
  min-width: 0;
}

.group.root {
  border: 0;
  padding: 0;
}

legend {
  font-weight: 600;
  padding: 0 var(--pn-space-1);
}

.field {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

.field label {
  font-weight: 500;
}

.check {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
}

.hint {
  margin: 0;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.req {
  color: var(--pn-danger);
  margin-left: 2px;
}

.msg {
  font-size: var(--pn-text-xs);
}

.item {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

.remove,
.add {
  align-self: flex-start;
  font-size: var(--pn-text-xs);
}

textarea {
  resize: vertical;
}

.mono {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
}
</style>
