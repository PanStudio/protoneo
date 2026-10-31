<script setup lang="ts">
// One question of the venue form: its answer, where the answer comes from,
// and the person's input. Human questions are inputs; a machine answer can be
// overridden, and an override is marked and can be undone.
import { computed, ref } from 'vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import { isOverride, ORIGIN_LABEL, type Answer, type FormField } from './model'

const props = defineProps<{ field: FormField; missing: boolean; machine: { value: Answer; origin: string } | null }>()
const emit = defineEmits<{ answer: [value: Answer | null] }>()

const overriding = ref(false)
const overridden = computed(() => isOverride(props.field))
const editable = computed(() => props.field.source === 'human' || overriding.value || overridden.value)
const name = computed(() => `f-${props.field.fieldId}`)
const tone = computed(() => (props.field.origin === 'ledger' ? 'link' : props.field.origin === 'report' ? 'neutral' : 'strong'))

function start(): void {
  overriding.value = true
  if (props.field.value !== null) emit('answer', props.field.value)
}

function undo(): void {
  overriding.value = false
  emit('answer', null)
}
</script>

<template>
  <li :class="['field', field.origin ?? 'none', { missing }]">
    <div class="head">
      <span class="q">{{ field.question }}<span v-if="field.required" class="req" aria-label="required"> *</span></span>
      <PBadge v-if="overridden" tone="warn">Overridden by you</PBadge>
      <PBadge v-else-if="field.origin" :tone="tone" mono>{{ ORIGIN_LABEL[field.origin] }}</PBadge>
      <PBadge v-else-if="missing" tone="bad">Needs your answer</PBadge>
    </div>
    <p v-if="field.instructions && field.instructions !== field.question" class="ins">{{ field.instructions }}</p>

    <template v-if="!editable">
      <p v-if="field.kind === 'text'" class="text">{{ field.value }}</p>
      <p v-else class="pick">{{ field.value === true ? 'Yes' : field.value === false ? 'No' : field.value }}</p>
      <PButton v-if="field.value !== null" size="sm" variant="ghost" icon="edit" @click="start">Override</PButton>
    </template>
    <template v-else>
      <div v-if="field.kind === 'choice'" class="opts" role="radiogroup" :aria-label="field.question">
        <label v-for="o in field.options" :key="o" class="pn-check">
          <input type="radio" :name="name" :value="o" :checked="field.value === o" @change="emit('answer', o)" />{{ o }}
        </label>
      </div>
      <label v-else-if="field.kind === 'confirm'" class="pn-check">
        <input type="checkbox" :checked="field.value === true" @change="emit('answer', ($event.target as HTMLInputElement).checked)" />{{ field.question }}
      </label>
      <textarea
        v-else
        class="pn-input text-in"
        rows="6"
        :value="typeof field.value === 'string' ? field.value : ''"
        :aria-label="field.question"
        @input="emit('answer', ($event.target as HTMLTextAreaElement).value || null)"
      />
      <p v-if="field.source !== 'human' && machine" class="was">
        {{ ORIGIN_LABEL[machine.origin as 'ledger' | 'report'] }}: <span>{{ machine.value }}</span>
        <PButton size="sm" variant="ghost" icon="refresh" @click="undo">Use this answer</PButton>
      </p>
    </template>
  </li>
</template>

<style scoped>
.field {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
  padding: 16px 0 16px 16px;
  border-top: 1px solid var(--pn-border);
  border-left: 3px solid var(--pn-border);
}

.field.ledger {
  border-left-color: var(--pn-accent);
}

.field.report {
  border-left-color: var(--pn-border-strong);
}

.field.human {
  border-left-color: var(--pn-text);
}

.field.missing {
  border-left-color: var(--pn-danger);
}

.head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.q {
  font-weight: 600;
}

.req {
  color: var(--pn-danger);
}

.ins,
.was {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.was span {
  font-family: var(--pn-font-read);
}

.text {
  font: 400 var(--pn-text-md) / 1.55 var(--pn-font-read);
  white-space: pre-wrap;
  max-width: var(--pn-reading-measure);
  max-height: 220px;
  overflow: auto;
}

.pick {
  font-weight: 500;
}

.opts {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.text-in {
  width: 100%;
  font-family: var(--pn-font-read);
}
</style>
