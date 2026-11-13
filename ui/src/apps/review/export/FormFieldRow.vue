<script setup lang="ts">
// One question of the venue form: its answer, where the answer comes from,
// and the person's input. Human questions are inputs; a machine answer can be
// overridden, and an override is marked and can be undone.
import { computed, ref } from 'vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import POwn from '../../../kernel/ui/POwn.vue'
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
  <li :class="['field', 'pn-card', { missing }]">
    <div class="head">
      <span class="q">{{ field.question }}<span v-if="field.required" class="req" aria-label="required"> *</span></span>
      <PBadge v-if="missing && field.value === null" tone="bad">Needs your answer</PBadge>
    </div>
    <p v-if="field.instructions && field.instructions !== field.question" class="ins">{{ field.instructions }}</p>

    <POwn v-if="!editable" by="panel" :label="field.origin ? ORIGIN_LABEL[field.origin] : 'No answer yet'">
      <template v-if="field.value !== null" #actions><PButton size="sm" variant="ghost" icon="edit" @click="start">Override</PButton></template>
      <p v-if="field.kind === 'text'" class="text">{{ field.value }}</p>
      <p v-else class="pick">{{ field.value === true ? 'Yes' : field.value === false ? 'No' : field.value }}</p>
    </POwn>
    <POwn v-else by="you" :label="overridden ? 'Yours · overrides the panel' : 'Yours'">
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
    </POwn>
    <p v-if="editable && field.source !== 'human' && machine" class="was">
      <span class="pn-label">{{ ORIGIN_LABEL[machine.origin as 'ledger' | 'report'] }}</span>
      <span class="old">{{ machine.value }}</span>
      <PButton size="sm" variant="ghost" icon="refresh" @click="undo">Use this answer</PButton>
    </p>
  </li>
</template>

<style scoped>
/* One question is one card. The answer sits behind its author's rule: hatched while it is
   the panel's, solid once it is yours. */
.field {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px var(--pn-space-4) var(--pn-space-4);
}

.field.missing {
  border-color: var(--pn-danger);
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
  max-height: 220px;
  overflow: auto;
}

.pick {
  font-weight: 550;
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
  padding: 8px 12px;
  border-radius: var(--pn-radius);
  background: var(--pn-surface-muted);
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
