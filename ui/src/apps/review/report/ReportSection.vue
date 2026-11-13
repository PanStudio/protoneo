<script setup lang="ts">
// One written section: the writer's prose with live event references, then
// its anchored quotes as numbered notes. A note opens its span in the source
// pane; an unverified quote is shown struck and labeled (rule 6).
import { computed } from 'vue'
import RecordProse from '../../../kernel/record/RecordProse.vue'
import PCite from '../../../kernel/record/PCite.vue'
import type { ReportSection } from '../../../kernel/report/adapters'
import PBadge from '../../../kernel/ui/PBadge.vue'
import POwn from '../../../kernel/ui/POwn.vue'

const props = defineProps<{ section: ReportSection; edited: boolean; editing: boolean; draft: string; activeSpan: string | null }>()
const emit = defineEmits<{ draft: [text: string] }>()
// The venue's own title says when only the committee reads a section.
const committeeOnly = computed(() => /\b(committee|confidential|chairs?|pc only)\b/i.test(props.section.title))
const quotes = computed(() => props.section.citations.filter((c) => c.spanId))
</script>

<template>
  <section :class="['sec', { private: committeeOnly }]" :aria-labelledby="`sec-${section.sectionId}`">
    <h2 :id="`sec-${section.sectionId}`">
      {{ section.title }}
      <PBadge v-if="committeeOnly" tone="strong">Committee only</PBadge>
      <PBadge v-if="section.status === 'failed'" tone="bad">Not written</PBadge>
    </h2>
    <p v-if="committeeOnly" class="who">Only the committee reads this section. It is not sent to the authors.</p>
    <POwn :by="edited || editing ? 'you' : 'panel'" :label="editing ? 'Yours · editing' : edited ? 'Yours · edited' : 'Panel draft'">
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
    </POwn>
    <div v-if="quotes.length" class="quotes">
      <span class="pn-label">{{ quotes.length }} {{ quotes.length === 1 ? 'quoted passage' : 'quoted passages' }}</span>
      <ol>
        <li v-for="(c, i) in quotes" :key="i" :class="{ active: activeSpan === c.spanId }">
          <PCite :quote="c.quote" :status="c.status" :citation="c" :lines="3" />
        </li>
      </ol>
    </div>
  </section>
</template>

<style scoped>
.sec {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.sec.private {
  padding: var(--pn-space-4);
  border: 1px dashed var(--pn-border-strong);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface-muted);
}

.who {
  margin-top: -6px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

h2 {
  font-size: var(--pn-text-lg);
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.edit {
  width: 100%;
  font-size: var(--pn-text-md);
  line-height: 1.55;
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

/* The quotes the section rests on, as slips under it. */
.quotes {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  margin-left: calc(var(--pn-rule-own) + var(--pn-space-3));
  padding-top: var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
}

.quotes ol {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.quotes li {
  margin-inline: -8px;
  padding: 5px 8px;
  border-radius: var(--pn-radius);
}

.quotes li.active {
  background: var(--pn-hl-on);
}
</style>
