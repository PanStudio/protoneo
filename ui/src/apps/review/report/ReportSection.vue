<script setup lang="ts">
// One written section of the report (spec 09): set as a page of a document, not
// a card. The panel's writer drafted it, so it carries a hatched pencil rule and
// the writer's name; once you edit it the rule is ink and it says so. Its quotes
// follow as numbered notes behind one line that says how many match the source,
// and a note opens its span in the source pane. An unmatched quote is struck and
// labeled (rule 6).
import { computed } from 'vue'
import RecordProse from '../../../kernel/record/RecordProse.vue'
import PCite from '../../../kernel/record/PCite.vue'
import type { ReportSection } from '../../../kernel/report/adapters'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PGrounding from '../../../kernel/ui/PGrounding.vue'
import PProvenance from '../../../kernel/ui/PProvenance.vue'

const props = defineProps<{ section: ReportSection; edited: boolean; editing: boolean; draft: string; activeSpan: string | null; index?: number }>()
const emit = defineEmits<{ draft: [text: string] }>()

// The venue's own title says when only the committee reads a section.
const committeeOnly = computed(() => /\b(committee|confidential|chairs?|pc only)\b/i.test(props.section.title))
const quotes = computed(() => props.section.citations.filter((c) => c.spanId))
const yours = computed(() => props.edited || props.editing)
</script>

<template>
  <section :id="`sec-${section.sectionId}`" :class="['sec', { private: committeeOnly, yours }]" :aria-labelledby="`sec-${section.sectionId}-h`">
    <header class="head">
      <span v-if="index" class="num" aria-hidden="true">{{ index }}</span>
      <h2 :id="`sec-${section.sectionId}-h`">{{ section.title }}</h2>
      <PBadge v-if="committeeOnly" tone="strong">Committee only</PBadge>
      <PBadge v-if="section.status === 'failed'" tone="bad">Not written</PBadge>
    </header>
    <p v-if="committeeOnly" class="who">Only the committee reads this section. It is not sent to the authors.</p>
    <p class="by">
      <span v-if="yours" class="ink"><span class="pn-sign pn-sign--ink" aria-hidden="true" />{{ editing ? 'Yours, editing' : 'Edited by you' }}<span class="from">from the panel's draft</span></span>
      <PProvenance v-else who="The panel's writer" />
    </p>
    <div class="body">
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
    </div>
    <PGrounding v-if="quotes.length" class="notes" open :statuses="quotes.map((c) => c.status)">
      <ol>
        <li v-for="(c, i) in quotes" :key="i" :class="{ active: activeSpan === c.spanId }">
          <PCite :quote="c.quote" :status="c.status" :citation="c" :lines="3" />
        </li>
      </ol>
    </PGrounding>
  </section>
</template>

<style scoped>
.sec {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  scroll-margin-top: var(--pn-space-4);
}

.sec.private {
  padding: var(--pn-space-4);
  border: 1px dashed var(--pn-border-strong);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface-muted);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: var(--pn-space-2) var(--pn-space-3);
}

.num {
  min-width: 1.5em;
  font: 500 var(--pn-text-md) var(--pn-font-mono);
  color: var(--pn-text-faint);
}

h2 {
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-xl);
  font-weight: 500;
  letter-spacing: -0.01em;
  line-height: 1.2;
}

.who {
  margin-top: -6px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.by {
  margin: calc(-1 * var(--pn-space-1)) 0 0;
}

.ink {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px var(--pn-space-2);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  color: var(--pn-ink);
}

.from {
  font-weight: 400;
  color: var(--pn-text-faint);
}

/* The words themselves: a reading face at reading size, with the rule of
   whoever holds them in the margin. Pencil is hatched; yours is ink. */
.body {
  position: relative;
  padding-left: calc(var(--pn-edge) + var(--pn-space-4));
}

.body::before {
  content: '';
  position: absolute;
  inset: 4px auto 4px 0;
  width: var(--pn-edge);
  border-radius: 2px;
  background: var(--pn-hatch);
}

.yours .body::before {
  background: var(--pn-ink);
}

.body :deep(.pn-prose) {
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-read);
  line-height: 1.65;
}

.edit {
  width: 100%;
  border-color: var(--pn-ink-line);
  font-size: var(--pn-text-md);
  line-height: 1.55;
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.notes {
  margin-left: calc(var(--pn-edge) + var(--pn-space-4));
}

.notes ol {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: var(--pn-space-2) 0 0;
  padding: 0;
  list-style: none;
}

.notes li {
  margin-inline: -8px;
  padding: 5px 8px;
  border-radius: var(--pn-radius);
}

.notes li.active {
  background: var(--pn-hl-on);
}
</style>
