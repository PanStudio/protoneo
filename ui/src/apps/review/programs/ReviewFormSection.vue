<script setup lang="ts">
// The venue's review form in form order, and who answers each question: the
// panel decides a criterion, the report writer drafts a section of the
// reviewer report, or the human reviewer answers it. The three sources are
// drawn differently so the owner can scan how the form will be filled.
import { computed } from 'vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import type { Criterion, FormField } from './store'

const props = defineProps<{ fields: FormField[]; criteria: Criterion[] }>()

const SOURCES = {
  criterion: { label: 'Panel decides', tone: 'link' },
  section: { label: 'Report writes', tone: 'strong' },
  human: { label: 'You answer', tone: 'neutral' },
} as const
const KINDS: Record<FormField['kind'], string> = { choice: 'Choice', text: 'Free text', confirm: 'Checkbox' }

const byId = computed(() => new Map(props.criteria.map((c) => [c.criterion_id, c])))
const counts = computed(() => ({
  criterion: props.fields.filter((f) => f.source === 'criterion').length,
  section: props.fields.filter((f) => f.source === 'section').length,
  human: props.fields.filter((f) => f.source === 'human').length,
}))

function sectionName(ref: string | null | undefined): string {
  return (ref ?? '').replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
}
</script>

<template>
  <div class="form">
    <p class="legend">
      <span class="key is-criterion"><PBadge tone="link" mono>Panel decides</PBadge> {{ counts.criterion }} from the ledger decisions</span>
      <span class="key is-section"><PBadge tone="strong" mono>Report writes</PBadge> {{ counts.section }} as sections of the reviewer report</span>
      <span class="key is-human"><PBadge mono>You answer</PBadge> {{ counts.human }} left to the human reviewer</span>
    </p>
    <ol class="rows">
      <li v-for="(f, i) in fields" :key="f.field_id" :class="['row', `is-${f.source}`]">
        <span class="n pn-mono pn-faint">{{ i + 1 }}</span>
        <div class="q">
          <p class="question">{{ f.question }}</p>
          <p class="pn-faint meta">{{ KINDS[f.kind] }}<template v-if="f.kind === 'choice'"> of {{ f.options.length }}</template> · {{ f.required ? 'Required' : 'Optional' }}</p>
        </div>
        <div class="who">
          <PBadge :tone="SOURCES[f.source].tone" mono>{{ SOURCES[f.source].label }}</PBadge>
          <template v-if="f.source === 'criterion'">
            <a v-if="f.ref && byId.get(f.ref)" :href="`#criterion-${f.ref}`" class="target">{{ byId.get(f.ref)!.title }}</a>
            <span v-else class="target pn-faint">criterion {{ f.ref }}</span>
            <ul v-if="f.kind === 'choice' && f.options.length" class="map">
              <li v-for="(o, k) in f.options" :key="o">
                <PScoreCell v-if="typeof f.values[k] === 'number'" :value="f.values[k] as number" :min="byId.get(f.ref ?? '')?.scale.min ?? 1" :max="byId.get(f.ref ?? '')?.scale.max ?? 5" size="sm" />
                <span v-else class="pn-mono val">{{ f.values[k] ?? '–' }}</span>
                <span class="opt">{{ o }}</span>
              </li>
            </ul>
          </template>
          <span v-else-if="f.source === 'section'" class="target">Reviewer report, section <b>{{ sectionName(f.ref) }}</b></span>
          <span v-else class="target pn-muted">The panel never scores this. Fill it in yourself when you submit the form.</span>
        </div>
      </li>
    </ol>
  </div>
</template>

<style scoped>
.form {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-top: 12px;
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 24px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.key {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.rows {
  list-style: none;
  margin: 0;
  padding: 0;
  border-top: 1px solid var(--pn-border);
}

.row {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr) minmax(0, 1fr);
  gap: 16px;
  padding: 14px 16px 14px 12px;
  border-bottom: 1px solid var(--pn-border);
  border-left: 4px solid transparent;
}

.row.is-criterion {
  border-left-color: var(--pn-accent);
}

.row.is-section {
  border-left-color: var(--pn-text);
}

.row.is-human {
  border-left: 4px dashed var(--pn-border-strong);
  background: var(--pn-surface-muted);
}

.question {
  font-weight: 600;
}

.meta {
  font-size: var(--pn-text-sm);
}

.who {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  font-size: var(--pn-text-sm);
}

.target {
  font-size: var(--pn-text-sm);
}

a.target {
  font-weight: 500;
}

.map {
  list-style: none;
  margin: 2px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.map li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 8px;
  align-items: center;
}

.opt {
  color: var(--pn-text-muted);
}

@media (max-width: 760px) {
  .row {
    grid-template-columns: 24px minmax(0, 1fr);
  }

  .who {
    grid-column: 2;
  }
}
</style>
