<script setup lang="ts">
// One question of the venue form: its answer, where the answer comes from,
// and the person's input. The panel's answer is an exchange in pencil with one
// action, Override; once you answer, the answer is yours, in ink, and the
// panel's answer it replaced stays in reach as a pencil slip you can restore.
import { computed, ref } from 'vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PExchange from '../../../kernel/ui/PExchange.vue'
import { isOverride, ORIGIN_LABEL, type Answer, type FormField } from './model'

const props = defineProps<{ field: FormField; missing: boolean; machine: { value: Answer; origin: string } | null }>()
const emit = defineEmits<{ answer: [value: Answer | null] }>()

const overriding = ref(false)
const overridden = computed(() => isOverride(props.field))
const editable = computed(() => props.field.source === 'human' || overriding.value || overridden.value)
const name = computed(() => `f-${props.field.fieldId}`)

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
  <li :class="['field', { missing }]">
    <div class="head">
      <span class="q">{{ field.question }}<span v-if="field.required" class="req" aria-label="required"> *</span></span>
      <PBadge v-if="missing && field.value === null" tone="bad">Needs your answer</PBadge>
    </div>
    <p v-if="field.instructions && field.instructions !== field.question" class="ins">{{ field.instructions }}</p>

    <PExchange v-if="!editable" kind="Answer" :who="field.origin ? ORIGIN_LABEL[field.origin] : 'The panel'" :lines="field.kind === 'text' ? 6 : 0" dense>
      <p v-if="field.value === null" class="none">No answer yet</p>
      <p v-else-if="field.kind === 'text'" class="text">{{ field.value }}</p>
      <p v-else class="pick">{{ field.value === true ? 'Yes' : field.value === false ? 'No' : field.value }}</p>
      <template v-if="field.value !== null" #actions><PButton size="sm" variant="ghost" icon="edit" @click="start">Override</PButton></template>
    </PExchange>
    <div v-else class="yours pn-yours">
      <span class="own"><span class="pn-sign pn-sign--ink" aria-hidden="true" />{{ overridden ? 'Yours · overrides the panel' : 'Yours' }}</span>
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
    </div>
    <p v-if="editable && field.source !== 'human' && machine" class="was pn-pencil">
      <span class="pn-label">{{ ORIGIN_LABEL[machine.origin as 'ledger' | 'report'] }}</span>
      <span class="old">{{ machine.value }}</span>
      <PButton size="sm" variant="ghost" icon="refresh" @click="undo">Use this answer</PButton>
    </p>
  </li>
</template>

<style scoped>
/* One question a row: the question in type, then the answer on its owner's material,
   pencil while it is the panel's, ink once it is yours. */
.field {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-block: var(--pn-space-4);
  border-top: 1px solid var(--pn-border);
}

.field:first-child {
  border-top: 0;
  padding-top: 0;
}

.field.missing .q {
  color: var(--pn-danger);
}

.head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.q {
  font-weight: 550;
}

.req {
  color: var(--pn-danger);
}

.ins {
  margin-top: -4px;
  max-width: 80ch;
  font-size: var(--pn-text-sm);
  line-height: 1.45;
  color: var(--pn-text-muted);
}

.text {
  font-size: var(--pn-text-md);
  line-height: 1.55;
  white-space: pre-wrap;
  max-width: 76ch;
  overflow-wrap: anywhere;
}

.pick {
  font-weight: 550;
}

.none {
  color: var(--pn-text-faint);
}

.yours {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: var(--pn-space-3) var(--pn-space-4);
}

.own {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--pn-ink);
  font-size: var(--pn-text-xs);
  font-weight: 650;
}

.opts {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-block: 2px;
}

.text-in {
  width: 100%;
}

/* The answer you replaced, kept in reach. */
.was {
  display: flex;
  align-items: baseline;
  gap: 4px 10px;
  flex-wrap: wrap;
  padding-block: 8px;
  padding-right: 12px;
  font-size: var(--pn-text-sm);
}

.old {
  flex: 1 1 200px;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  overflow: hidden;
  color: var(--pn-text-muted);
}
</style>
