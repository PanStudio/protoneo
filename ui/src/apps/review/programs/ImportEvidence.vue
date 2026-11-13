<script setup lang="ts">
// Where an imported program came from: the model that drafted it, the form
// and the CFP, and for every criterion the quotes from the form that support
// it, each checked against its span and one click from the source.
import { useRouter } from 'vue-router'
import PCite from '../../../kernel/record/PCite.vue'
import POwn from '../../../kernel/ui/POwn.vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import type { Program } from './store'

// A confirmed program's evidence is reference: each criterion folds to one line.
const props = defineProps<{ program: Program & { origin: NonNullable<Program['origin']> }; folded?: boolean }>()
const router = useRouter()

function quotes(id: string) {
  return props.program.origin.evidence[id] ?? []
}
function matched(id: string): number {
  return quotes(id).filter((q) => q.status === 'verified').length
}
</script>

<template>
  <div class="origin">
    <dl class="meta">
      <dt>Drafted by</dt>
      <dd><POwn by="panel" inline><span class="pn-mono">{{ program.origin.model || 'Unknown model' }}</span></POwn></dd>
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
    <component :is="folded ? 'details' : 'article'" v-for="c in program.criteria" :key="c.criterion_id" class="crit">
      <component :is="folded ? 'summary' : 'div'" class="head">
        <span v-if="folded" class="title">{{ c.title }}</span>
        <a v-else :href="`#criterion-${c.criterion_id}`" class="title">{{ c.title }}</a>
        <span class="pn-mono pn-faint">{{ c.criterion_id }}</span>
        <span v-if="folded && quotes(c.criterion_id).length" class="pn-faint count">{{ quotes(c.criterion_id).length }} {{ quotes(c.criterion_id).length === 1 ? 'quote' : 'quotes' }}, {{ matched(c.criterion_id) }} match</span>
        <PBadge v-if="!quotes(c.criterion_id).length" tone="warn" mono>No evidence</PBadge>
      </component>
      <ul v-if="quotes(c.criterion_id).length" class="quotes">
        <li v-for="(q, i) in quotes(c.criterion_id)" :key="i">
          <PBadge v-if="q.status === 'missing_span'" tone="warn" mono>Span missing</PBadge>
          <PCite v-if="q.span_id" :quote="q.quote" :status="q.status" :span="`s:${q.span_id.slice(q.span_id.lastIndexOf(':') + 1).replace(/^0+(?=\d{3})/, '')}`" @open="router.push({ path: `/sources/${program.origin.form_source_id}`, query: { span: q.span_id } })" />
          <POwn v-else by="source" inline>{{ q.quote }}</POwn>
        </li>
      </ul>
      <p v-else class="pn-muted none">The import found no quote in the form for this criterion. Check its description and scale yourself.</p>
    </component>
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

summary.head {
  min-height: 40px;
  cursor: pointer;
}

.count {
  margin-left: auto;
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
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-items: baseline;
}

.quotes :deep(.quote) { font-size: var(--pn-text-source); }
.quotes :deep(.chip) { max-width: 100%; flex-wrap: wrap; }
.quotes :deep(.loc) { white-space: normal; overflow-wrap: anywhere; }
.pn-mono { font-size: var(--pn-text-xs); }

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
