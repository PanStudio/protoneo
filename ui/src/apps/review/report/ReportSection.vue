<script setup lang="ts">
// One written section: the writer's prose with live event references, then
// its anchored quotes as numbered notes. A note opens its span in the source
// pane; an unverified quote is shown struck and labeled (rule 6).
import { useRecord } from '../../../kernel/record/context'
import RecordProse from '../../../kernel/record/RecordProse.vue'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import type { ReportSection } from '../../../kernel/report/adapters'
import PBadge from '../../../kernel/ui/PBadge.vue'

defineProps<{ section: ReportSection; edited: boolean; editing: boolean; draft: string; activeSpan: string | null }>()
const emit = defineEmits<{ draft: [text: string] }>()
const record = useRecord()
</script>

<template>
  <section class="sec" :aria-labelledby="`sec-${section.sectionId}`">
    <h2 :id="`sec-${section.sectionId}`">
      {{ section.title }}
      <PBadge v-if="edited" tone="warn">Edited by a person</PBadge>
      <PBadge v-if="section.status === 'failed'" tone="bad">Not written</PBadge>
    </h2>
    <textarea
      v-if="editing"
      class="pn-input edit"
      rows="10"
      :value="draft"
      :aria-label="`Text of ${section.title}`"
      @input="emit('draft', ($event.target as HTMLTextAreaElement).value)"
    />
    <template v-else>
      <p v-if="section.error" class="err">{{ section.error }}</p>
      <RecordProse v-if="section.bodyMd" :text="section.bodyMd" />
    </template>
    <ol v-if="section.citations.some((c) => c.spanId)" class="notes">
      <li
        v-for="(c, i) in section.citations.filter((x) => x.spanId)"
        :key="i"
        :class="['note', { active: activeSpan === c.spanId, off: c.status !== 'verified' }]"
      >
        <button type="button" class="q" :data-connect="activeSpan === c.spanId ? 'from' : undefined" @click="record?.openCitation(c, $event.currentTarget as HTMLElement)">
          “{{ c.quote }}”
        </button>
        <VerifyMark :status="c.status" />
      </li>
    </ol>
  </section>
</template>

<style scoped>
.sec {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

h2 {
  font-size: var(--pn-text-lg);
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.edit {
  font-family: var(--pn-font-read);
  font-size: var(--pn-read-size);
  line-height: 1.55;
  max-width: var(--pn-reading-measure);
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.notes {
  margin: 0;
  padding-left: 1.6em;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.note::marker {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
}

.note {
  padding-left: 4px;
}

.note > * {
  vertical-align: middle;
}

.q {
  border: 0;
  padding: 1px 4px;
  margin-right: 6px;
  background: none;
  color: var(--pn-text-muted);
  font: italic 400 var(--pn-read-size)/1.5 var(--pn-font-read);
  text-align: left;
  cursor: pointer;
}

.q:hover {
  color: var(--pn-accent);
}

.active .q {
  color: var(--pn-text);
  background: var(--pn-hl-on);
}

.off .q {
  text-decoration: line-through;
  text-decoration-color: var(--pn-warn);
}
</style>
