<script setup lang="ts">
// Where an imported program came from: the model that drafted it, the form
// and the CFP, and for every criterion the quotes from the form that support
// it, each checked against its span and one click from the source.
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import type { Program } from './store'

defineProps<{ program: Program & { origin: NonNullable<Program['origin']> } }>()
</script>

<template>
  <div class="origin">
    <dl class="meta">
      <dt>Drafted by</dt>
      <dd class="pn-mono">{{ program.origin.model || 'unknown model' }}</dd>
      <dt>Review form</dt>
      <dd><RouterLink :to="`/sources/${program.origin.form_source_id}`">Open the form as imported</RouterLink></dd>
      <dt>Call for papers</dt>
      <dd>
        <a v-if="program.origin.cfp && /^https?:\/\//.test(program.origin.cfp)" :href="program.origin.cfp" target="_blank" rel="noopener">{{ program.origin.cfp }}</a>
        <span v-else-if="program.origin.cfp">{{ program.origin.cfp }}</span>
        <span v-else-if="program.venue">Pasted text</span>
        <span v-else class="pn-faint">None given</span>
      </dd>
    </dl>
    <article v-for="c in program.criteria" :key="c.criterion_id" class="crit">
      <div class="head">
        <a :href="`#criterion-${c.criterion_id}`" class="title">{{ c.title }}</a>
        <span class="pn-mono pn-faint">{{ c.criterion_id }}</span>
        <PBadge v-if="!(program.origin.evidence[c.criterion_id] ?? []).length" tone="warn" mono>No evidence</PBadge>
      </div>
      <ul v-if="(program.origin.evidence[c.criterion_id] ?? []).length" class="quotes">
        <li v-for="(q, i) in program.origin.evidence[c.criterion_id]" :key="i">
          <PBadge v-if="q.status === 'missing_span'" tone="warn" mono>Span missing</PBadge>
          <VerifyMark v-else :status="q.status" />
          <RouterLink v-if="q.span_id" class="quote" :to="{ path: `/sources/${program.origin.form_source_id}`, query: { span: q.span_id } }">“{{ q.quote }}”</RouterLink>
          <span v-else class="quote plain">“{{ q.quote }}”</span>
        </li>
      </ul>
      <p v-else class="pn-muted none">The import found no quote in the form for this criterion. Check its description and scale yourself.</p>
    </article>
  </div>
</template>

<style scoped>
.origin {
  display: flex;
  flex-direction: column;
}

.meta {
  display: grid;
  grid-template-columns: 140px minmax(0, 1fr);
  gap: 6px 12px;
  margin: 12px 0;
  font-size: var(--pn-text-sm);
}

dt {
  color: var(--pn-text-faint);
}

dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.crit {
  padding: 14px 0;
  border-top: 1px solid var(--pn-border);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  font-size: var(--pn-text-sm);
}

.title {
  font-size: var(--pn-text-md);
  font-weight: 600;
  color: var(--pn-text);
}

.quotes {
  list-style: none;
  margin: 8px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.quotes li {
  display: grid;
  grid-template-columns: 130px minmax(0, 1fr);
  gap: 12px;
  align-items: baseline;
}

.quote {
  font-family: var(--pn-font-read);
  font-style: italic;
  font-size: var(--pn-text-md);
  line-height: 1.45;
  max-width: var(--pn-reading-measure);
}

.plain {
  color: var(--pn-text-muted);
}

.none {
  margin-top: 6px;
  font-size: var(--pn-text-sm);
}

@media (max-width: 700px) {
  .quotes li {
    grid-template-columns: minmax(0, 1fr);
    gap: 4px;
  }

  .meta {
    grid-template-columns: minmax(0, 1fr);
  }

  dd {
    margin-bottom: 6px;
  }
}
</style>
