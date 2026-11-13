<script setup lang="ts">
// One paper in the sources list: its title in the source's own serif, its
// facts on one quiet line, where the reader stands with it as a strip of its
// pages, and the verb at the right edge. The whole row opens the paper.
import { computed } from 'vue'
import { progressOf } from '../reading/progress'
import PButton from '../ui/PButton.vue'
import PIcon from '../ui/PIcon.vue'
import PStatus from '../ui/PStatus.vue'
import PWorking from '../ui/PWorking.vue'
import { formatWhen } from '../ui/status'
import type { SourceInfo } from './adapters'
import { READ_VERB, factsOf, pagesOf, readStateOf } from './sourcesList'

const props = defineProps<{ source: SourceInfo }>()

const STRIP_MAX = 32
const progress = computed(() => progressOf(props.source.sourceId))
const state = computed(() => readStateOf(props.source, progress.value))
const facts = computed(() => [...factsOf(props.source), props.source.createdAt && `added ${formatWhen(props.source.createdAt).toLowerCase()}`].filter((f): f is string => !!f))
const pages = computed(() => progress.value?.pages ?? pagesOf(props.source))
const read = computed(() => progress.value?.read.size ?? 0)
// One cell a page; a long document folds pages into cells so the strip keeps its width.
const cells = computed(() => {
  const n = pages.value
  if (!n) return []
  const size = Math.ceil(n / STRIP_MAX)
  const out: boolean[] = []
  for (let first = 1; first <= n; first += size) {
    let on = false
    for (let p = first; p < first + size && p <= n; p++) if (progress.value?.read.has(p)) on = true
    out.push(on)
  }
  return out
})
const where = computed(() => {
  if (state.value === 'unread') return 'Not opened yet'
  if (state.value === 'read') return 'Read through'
  return `${read.value} of ${pages.value} ${pages.value === 1 ? 'page' : 'pages'} read`
})
const to = computed(() => ({ name: 'source', params: { sourceId: props.source.sourceId } }))
const verb = computed(() => READ_VERB[state.value])
</script>

<template>
  <li :class="['pn-open-row', 'source-row', `is-${state}`]">
    <div class="say">
      <RouterLink class="name pn-source-title pn-cover" :to="to">{{ source.title || 'Untitled document' }}</RouterLink>
      <p class="facts">
        <span class="pn-sign pn-sign--paper" aria-hidden="true" />
        <span v-for="f in facts" :key="f">{{ f }}</span>
        <span class="pn-mono parser" :title="`Parsed by ${source.parser}`">{{ source.parser }}</span>
      </p>
    </div>
    <div class="where">
      <PWorking v-if="state === 'parsing'" inline label="Parsing the paper" :phase="source.status === 'pending' ? 'Queued' : null" :since="source.createdAt" />
      <template v-else-if="state === 'failed'">
        <PStatus status="failed" label="Could not parse" />
        <span class="why">{{ source.error || 'The parser stopped without saying why.' }} Upload the file again, or try another format.</span>
      </template>
      <template v-else>
        <span v-if="cells.length" class="strip" role="img" :aria-label="where">
          <span v-for="(on, i) in cells" :key="i" :class="['cell', { on }]" />
        </span>
        <span class="said">{{ where }}</span>
      </template>
    </div>
    <PButton v-if="verb" size="sm" :to="to" class="verb">{{ verb }}</PButton>
    <span v-else class="verb" />
    <PIcon class="pn-chev" name="right" :size="16" />
  </li>
</template>

<style scoped>
.source-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(170px, 24%) 9.5rem auto;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-gutter);
  padding: var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
}

.say {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.name {
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  line-height: 1.3;
  overflow-wrap: anywhere;
  text-wrap: pretty;
}

.name:hover {
  text-decoration: none;
}

.facts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px var(--pn-space-3);
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.facts .pn-sign {
  height: 12px;
  margin-right: calc(-1 * var(--pn-space-1));
}

.parser {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.where {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  font-size: var(--pn-text-sm);
}

/* The paper's pages side by side; the ones you have read are filled. */
.strip {
  display: flex;
  gap: 2px;
  max-width: 100%;
}

.cell {
  flex: 0 1 7px;
  min-width: 2px;
  height: 12px;
  border-radius: 1px;
  box-shadow: inset 0 0 0 1px var(--pn-border-strong);
}

.cell.on {
  background: var(--pn-text-muted);
  box-shadow: none;
}

.said {
  color: var(--pn-text-muted);
}

.is-unread .said {
  color: var(--pn-text-faint);
}

.why {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.45;
}

.verb {
  justify-self: end;
}

.pn-chev {
  align-self: center;
}

:global([data-density='compact']) .source-row .name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  overflow-wrap: normal;
}

@container shell-main (max-width: 700px) {
  .source-row {
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: start;
  }

  .say {
    grid-column: 1 / -1;
  }

  .where {
    grid-column: 1;
    align-self: center;
  }

  .pn-chev {
    display: none;
  }
}
</style>
