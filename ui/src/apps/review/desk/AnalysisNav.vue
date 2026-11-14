<script setup lang="ts">
// The paper analysis as one navigator group: what the paper claims and how it
// argues it, in reading order of an argument. A node whose quote failed says so.
// It is a machine's reading, so it sits in pencil under a line saying which
// machine, and starts folded so the paper's own contents lead.
import { computed, ref } from 'vue'
import { localityOf } from '../../../kernel/reading/locality'
import VerifyMark from '../../../kernel/record/VerifyMark.vue'
import MarkGlyph from '../../../kernel/source/MarkGlyph.vue'
import NavGroup from '../../../kernel/source/NavGroup.vue'
import type { SpanMark } from '../../../kernel/source/layers'
import { useSystemStore } from '../../../kernel/stores/system'
import PIcon from '../../../kernel/ui/PIcon.vue'
import PProvenance from '../../../kernel/ui/PProvenance.vue'
import { formatTokens, formatWhen } from '../../../kernel/ui/status'
import type { AnalysisNode, PaperAnalysis } from './layers'

const props = defineProps<{ analysis: PaperAnalysis | null; error: string | null; active: AnalysisNode | null; storageKey: string }>()
const emit = defineEmits<{ node: [node: AnalysisNode] }>()

const GROUPS: { type: AnalysisNode['type']; label: string }[] = [
  { type: 'contribution', label: 'Contributions' },
  { type: 'claim', label: 'Claims' },
  { type: 'method', label: 'Methods' },
  { type: 'workload', label: 'Workloads' },
  { type: 'metric', label: 'Metrics' },
  { type: 'baseline', label: 'Baselines' },
  { type: 'result', label: 'Results' },
  { type: 'limitation', label: 'Limitations' },
  { type: 'assumption', label: 'Assumptions' },
]

function glyph(hollow: boolean): SpanMark {
  return { id: '', spanId: '', layer: 'graph', shape: 'entity', color: 'var(--pn-accent)', hollow, label: '' }
}

function readClosed(): Set<string> {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(props.storageKey) ?? '[]')
    return new Set(Array.isArray(parsed) ? parsed.map(String) : [])
  } catch {
    return new Set()
  }
}
const closed = ref(readClosed())

function toggle(id: string): void {
  const next = new Set(closed.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  closed.value = next
  try {
    localStorage.setItem(props.storageKey, JSON.stringify([...next]))
  } catch {
    // The choice just lasts for this page view.
  }
}

const system = useSystemStore()
void system.loadSummary()
const prov = computed(() => {
  const a = props.analysis
  if (a?.status !== 'done') return null
  const tokens = Number(a.usage?.total_tokens ?? 0)
  return {
    model: a.model,
    where: localityOf(a.model, system.lineup?.roles ?? []),
    cost: tokens > 0 ? `${formatTokens(tokens)} tokens` : 'cost not recorded',
    when: a.finished_at ? formatWhen(a.finished_at) : 'time not recorded',
    dropped: a.dropped,
  }
})

const groups = computed(() => GROUPS.map((g) => ({ ...g, nodes: (props.analysis?.nodes ?? []).filter((n) => n.type === g.type) })))
const count = computed(() => (props.analysis?.status === 'done' ? props.analysis.nodes.length : null))

const status = computed(() => {
  const a = props.analysis
  if (props.error) return { bad: true, text: `Could not read the analysis: ${props.error}` }
  if (!a) return { bad: false, text: 'Loading the analysis.' }
  if (a.status === 'failed') return { bad: true, text: `The analysis failed: ${a.error ?? a.stages.find((s) => s.status === 'failed')?.detail ?? 'no reason recorded.'}` }
  if (a.status === 'none') return { bad: false, text: 'No analysis has run on this paper.' }
  if (a.status === 'waiting') return { bad: false, text: 'The analysis is waiting to start.' }
  if (a.status === 'running') {
    const done = a.stages.filter((s) => s.status === 'done').length
    const now = a.stages.find((s) => s.status === 'running')
    return { bad: false, text: `Analyzing, step ${Math.min(done + 1, a.stages.length)} of ${a.stages.length}${now ? `: ${now.label}` : ''}.` }
  }
  return null
})
</script>

<template>
  <NavGroup id="analysis" label="Analysis" sign="pencil" :count="count">
  <div class="analysis">
    <p v-if="status" class="status" :class="{ bad: status.bad }" :role="status.bad ? 'alert' : 'status'">{{ status.text }}</p>
    <div v-else-if="prov" class="prov">
      <PProvenance who="Paper analysis" :model="prov.model" :where="prov.where" :cost="prov.cost" :when="prov.when" />
      <p class="read">A machine’s reading of the paper. Open an item to check it against the page.<template v-if="prov.dropped"> {{ prov.dropped }} {{ prov.dropped === 1 ? 'item was' : 'items were' }} dropped because the quote was not found.</template></p>
    </div>
    <section v-for="g in groups" :key="g.type" class="group" :data-analysis-group="g.type">
      <button type="button" class="head" :aria-expanded="!closed.has(g.type)" @click="toggle(g.type)">
        <PIcon :name="closed.has(g.type) ? 'right' : 'down'" :size="14" />
        <span class="pn-label">{{ g.label }}</span><span class="count">{{ g.nodes.length }}</span>
      </button>
      <template v-if="!closed.has(g.type)">
        <p v-if="!g.nodes.length" class="none">None found.</p>
        <button
          v-for="n in g.nodes"
          :key="n.node_id"
          type="button"
          class="row"
          :class="{ on: n.node_id === active?.node_id }"
          :data-node="n.node_id"
          @click="emit('node', n)"
        >
          <MarkGlyph class="glyph" :mark="glyph(!n.verified)" />
          <span class="what">
            <span class="label">{{ n.label }}</span>
            <span v-if="n.page !== null && n.page !== undefined" class="sub">p. {{ n.page }}</span>
            <VerifyMark v-if="!n.verified" status="unverified" />
          </span>
        </button>
      </template>
    </section>
  </div>
  </NavGroup>
</template>

<style scoped>
.analysis {
  display: flex;
  flex-direction: column;
}

.prov {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin: 0 6px var(--pn-space-1);
  padding: var(--pn-space-2);
  border-radius: var(--pn-radius);
  background: var(--pn-pencil-ground);
}

.read {
  color: var(--pn-pencil-text);
  font-size: var(--pn-text-xs);
  line-height: 1.4;
}

.status {
  padding: 0 var(--pn-space-3) var(--pn-space-2);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.status.bad {
  color: var(--pn-danger);
  overflow-wrap: anywhere;
}

.group {
  display: flex;
  flex-direction: column;
}

.head {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  padding: 0 var(--pn-space-3) 0 var(--pn-space-4);
  border: 0;
  background: none;
  color: var(--pn-text-faint);
  cursor: pointer;
}

.count {
  margin-left: auto;
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.none {
  padding: 0 var(--pn-space-2) var(--pn-space-2) var(--pn-space-6);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.row {
  display: flex;
  gap: var(--pn-space-2);
  width: calc(100% - 12px);
  min-height: 36px;
  margin-inline: 6px;
  padding: 6px var(--pn-space-2) 6px var(--pn-space-5);
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) / 1.35 var(--pn-font);
  text-align: left;
  cursor: pointer;
}

.row:hover {
  background: var(--pn-surface-muted);
}

.row.on {
  box-shadow: inset 2px 0 0 var(--pn-ink);
}

.glyph {
  margin-top: 2px;
}

.what {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  min-width: 0;
}

.label {
  overflow-wrap: anywhere;
}

.sub {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}
</style>
