<script setup lang="ts">
// Where an imported program came from, and for every criterion the model's
// reading of the form with the quotes it stands on. While the program is a
// draft each reading is pencil and its quotes are open for checking; once you
// confirm the program the readings are inked and fold to a line each.
import { useRouter } from 'vue-router'
import PCite from '../../../kernel/record/PCite.vue'
import { provideSourceNoun } from '../../../kernel/record/verify'
import PExchange from '../../../kernel/ui/PExchange.vue'
import POwn from '../../../kernel/ui/POwn.vue'
import type { Citation, Program } from './store'

const props = defineProps<{ program: Program & { origin: NonNullable<Program['origin']> }; folded?: boolean }>()
const router = useRouter()
// The quotes here come from the venue's form, not a paper.
provideSourceNoun('form')

function quotes(id: string): Citation[] {
  return props.program.origin.evidence[id] ?? []
}

function spanLabel(spanId: string): string {
  return `s:${spanId.slice(spanId.lastIndexOf(':') + 1).replace(/^0+(?=\d{3})/, '')}`
}

function openSpan(spanId: string): void {
  void router.push({ path: `/sources/${props.program.origin.form_source_id}`, query: { span: spanId } })
}
</script>

<template>
  <div class="origin">
    <dl class="meta">
      <div>
        <dt>Drafted by</dt>
        <dd><span class="pn-sign pn-sign--pencil" aria-hidden="true" /> <span class="pn-mono">{{ program.origin.model || 'Unknown model' }}</span></dd>
      </div>
      <div>
        <dt>Review form</dt>
        <dd><RouterLink :to="`/sources/${program.origin.form_source_id}`">Open the form as imported</RouterLink></dd>
      </div>
      <div>
        <dt>Call for papers</dt>
        <dd>
          <a v-if="program.origin.cfp && /^https?:\/\//.test(program.origin.cfp)" :href="program.origin.cfp" target="_blank" rel="noopener">{{ program.origin.cfp }}</a>
          <span v-else-if="program.origin.cfp">{{ program.origin.cfp }}</span>
          <span v-else-if="program.venue">Pasted text</span>
          <span v-else class="pn-faint">None given</span>
        </dd>
      </div>
    </dl>
    <ol class="readings">
      <li v-for="c in program.criteria" :key="c.criterion_id">
        <PExchange
          kind="Reading"
          who="Form reader"
          :model="program.origin.model || null"
          :title="c.title"
          :state="folded ? 'accepted' : 'idle'"
          :statuses="quotes(c.criterion_id).map((q) => q.status)"
          :lines="folded ? 2 : 0"
          dense
        >
          <template #aside><a :href="`#criterion-${c.criterion_id}`" class="jump">See the criterion</a></template>
          <p v-if="c.description" class="pn-prose reading">{{ c.description }}</p>
          <ul v-if="!folded && quotes(c.criterion_id).length" class="quotes">
            <li v-for="(q, i) in quotes(c.criterion_id)" :key="i">
              <PCite v-if="q.span_id" :quote="q.quote" :status="q.status" :span="spanLabel(q.span_id)" @open="openSpan(q.span_id)" />
              <POwn v-else by="source" inline>{{ q.quote }}</POwn>
            </li>
          </ul>
          <template v-if="!quotes(c.criterion_id).length" #note>
            <p class="none">The import found no quote in the form for this criterion. Check its description and scale yourself.</p>
          </template>
          <template v-if="folded && quotes(c.criterion_id).length" #quotes>
            <ul class="quotes">
              <li v-for="(q, i) in quotes(c.criterion_id)" :key="i">
                <PCite v-if="q.span_id" :quote="q.quote" :status="q.status" :span="spanLabel(q.span_id)" @open="openSpan(q.span_id)" />
                <POwn v-else by="source" inline>{{ q.quote }}</POwn>
              </li>
            </ul>
          </template>
        </PExchange>
      </li>
    </ol>
  </div>
</template>

<style scoped>
.origin {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.meta {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin: 0;
  font-size: var(--pn-text-sm);
  border-bottom: 1px solid var(--pn-border);
}

.meta > div {
  padding: 0 var(--pn-space-4) var(--pn-space-3) 0;
  min-width: 0;
}

.meta > div + div {
  padding-left: var(--pn-space-4);
  border-left: 1px solid var(--pn-border);
}

dt {
  margin-bottom: 2px;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.readings {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.jump {
  font-size: var(--pn-text-xs);
}

.reading {
  max-width: 76ch;
  font-size: var(--pn-text-sm);
}

.quotes {
  list-style: none;
  margin: var(--pn-space-3) 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.quotes :deep(.chip) {
  max-width: 100%;
  flex-wrap: wrap;
}

.quotes :deep(.loc) {
  white-space: normal;
  overflow-wrap: anywhere;
}

.none {
  color: var(--pn-warn);
  font-size: var(--pn-text-sm);
}

.pn-mono {
  font-size: var(--pn-text-xs);
}

@container shell-main (max-width: 700px) {
  .meta {
    grid-template-columns: minmax(0, 1fr);
    border-bottom: 0;
  }

  .meta > div,
  .meta > div + div {
    padding: var(--pn-space-2) 0;
    border-left: 0;
    border-bottom: 1px solid var(--pn-border);
  }
}
</style>
