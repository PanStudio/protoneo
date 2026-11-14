<script setup lang="ts">
// The claims map: what the paper claims and contributes, each graded on the
// results the paper itself puts behind it, with what the panel said beside it.
// A machine's reading, so it is a pencil note, signed, and says what it cannot
// tell. The strip on top counts the grades and filters by them; j and k walk
// the claims, each opening on its page.
import { computed, nextTick, ref } from 'vue'
import { localityOf } from '../../../kernel/reading/answer'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import type { Roster } from '../../../kernel/run/display'
import type { ObjectEntry, Span } from '../../../kernel/source/adapters'
import { useSystemStore } from '../../../kernel/stores/system'
import PButton from '../../../kernel/ui/PButton.vue'
import PProvenance from '../../../kernel/ui/PProvenance.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { formatWhen } from '../../../kernel/ui/status'
import ClaimCard from './ClaimCard.vue'
import { useClaimsAid } from './claimsAid'
import { composeClaims, SUPPORT, type MapClaim, type Support } from './claimsMap'
import type { DeskCrux, PaperAnalysis } from './layers'
import SupportGlyph from './SupportGlyph.vue'

const props = defineProps<{
  sourceId: string
  analysis: PaperAnalysis | null
  analysisError: string | null
  spans: readonly Span[]
  objects: readonly ObjectEntry[]
  ledger: readonly LedgerEntry[]
  cruxes: readonly DeskCrux[]
  who: Roster | null
  /** The span in hand: the claim resting on it is the current one. */
  held: string | null
  /** The map is in view: only then is it read. */
  shown: boolean
}>()
const emit = defineEmits<{ span: [spanId: string, quote: string | null]; ask: [] }>()

const GRADES: readonly Support[] = ['held', 'thin', 'open']

const root = ref<HTMLElement | null>(null)
const { aid, error } = useClaimsAid(() => props.sourceId, () => props.analysis, () => props.shown)
const order = computed(() => new Map(props.spans.map((s, i) => [s.spanId, i])))
const pages = computed(() => new Map(props.spans.map((s) => [s.spanId, s.locator.page ?? null])))
const map = computed(() =>
  aid.value
    ? composeClaims({
        aid: aid.value, analysis: props.analysis, order: order.value, pageOf: (id) => pages.value.get(id) ?? null,
        objects: props.objects, ledger: props.ledger, cruxes: props.cruxes, sourceId: props.sourceId,
      })
    : null,
)

const filter = ref<Support | null>(null)
const openId = ref<string | null>(null)

const system = useSystemStore()
void system.loadSummary()
const prov = computed(() => {
  const a = props.analysis
  if (a?.status !== 'done') return null
  return { model: a.model, where: localityOf(a.model, system.lineup?.roles ?? []), when: a.finished_at ? formatWhen(a.finished_at) : null }
})

const state = computed(() => {
  const a = props.analysis
  if (props.analysisError) return `Could not read the paper’s analysis: ${props.analysisError}`
  if (!a) return null
  if (a.status === 'none') return 'No analysis has run on this paper, so there are no claims to map yet.'
  if (a.status === 'failed') return 'The analysis failed, so there are no claims to map.'
  if (a.status !== 'done') {
    const done = a.stages.filter((s) => s.status === 'done').length
    return `The map follows the analysis, at step ${Math.min(done + 1, a.stages.length)} of ${a.stages.length}.`
  }
  if (error.value) return `Could not read the claims: ${error.value}`
  return map.value && !map.value.contributions.length && !map.value.claims.length ? 'The analysis found no claim it could rest on a quote.' : null
})
// Painted once there is something to say, so nothing below moves as it arrives.
const ready = computed(() => !!state.value || !!map.value)

const groups = computed(() => {
  const keep = (list: MapClaim[]) => (filter.value ? list.filter((c) => c.support === filter.value) : list)
  const m = map.value
  if (!m) return []
  return [
    { id: 'contributions', title: 'What it contributes', all: m.contributions.length, items: keep(m.contributions) },
    { id: 'claims', title: 'What it claims', all: m.claims.length, items: keep(m.claims) },
  ].filter((g) => g.all)
})
const total = computed(() => (map.value ? GRADES.reduce((n, s) => n + map.value!.counts[s], 0) : 0))
const walk = computed(() => groups.value.flatMap((g) => g.items))

/** Every span the claim's card can open, so a click on any keeps it current. */
const spansOf = (c: MapClaim) => new Set([c.spanId, ...c.backing.map((b) => b.spanId), ...c.limits.map((b) => b.spanId), ...c.said.map((s) => s.spanId)])
const current = computed(() => {
  const open = walk.value.find((c) => c.nodeId === openId.value)
  if (open && (!props.held || spansOf(open).has(props.held))) return open.nodeId
  return walk.value.find((c) => c.spanId === props.held)?.nodeId ?? null
})

function show(c: MapClaim): void {
  openId.value = c.nodeId
  if (c.spanId) emit('span', c.spanId, c.quote)
}

function toggle(c: MapClaim): void {
  if (openId.value === c.nodeId) openId.value = null
  else show(c)
}

function pick(grade: Support): void {
  filter.value = filter.value === grade ? null : grade
}

/** The next claim, opened and shown on its page; false at either end. */
function step(dir: 1 | -1): boolean {
  const list = walk.value
  const at = list.findIndex((c) => c.nodeId === (current.value ?? openId.value))
  const next = list[at === -1 ? (dir > 0 ? 0 : list.length - 1) : at + dir]
  if (!next) return false
  show(next)
  void nextTick(() => root.value?.querySelector(`[data-line="${CSS.escape(next.nodeId)}"]`)?.scrollIntoView({ block: 'nearest' }))
  return true
}

defineExpose({ step })
</script>

<template>
  <div ref="root" class="claims-panel">
    <PSkeleton v-if="!ready" :lines="9" />
    <template v-else>
      <header class="slip">
        <PProvenance who="Claims map" :model="prov?.model ?? null" :where="prov?.where ?? null" :when="prov?.when ?? null" />
        <p class="lede">Each claim with the results the paper puts behind it. Support is read from the paper alone; the panel’s view sits beside it.</p>
      </header>

      <p v-if="state" class="quiet state">{{ state }}</p>

      <div v-if="map && total" class="tally">
        <div class="bar" aria-hidden="true">
          <span v-for="s in GRADES" v-show="map.counts[s]" :key="s" :class="['seg', s]" :style="{ flexGrow: map.counts[s] }" />
        </div>
        <div class="keys" role="group" aria-label="Show only the claims that are">
          <button v-for="s in GRADES" :key="s" type="button" class="key" :aria-pressed="filter === s" :disabled="!map.counts[s]" @click="pick(s)">
            <SupportGlyph :support="s" /><b class="n">{{ map.counts[s] }}</b> {{ SUPPORT[s].toLowerCase() }}
          </button>
        </div>
      </div>

      <div v-if="groups.length" class="pn-note note">
        <section v-for="g in groups" :key="g.id" class="part" :aria-labelledby="`claims-${g.id}`">
          <h3 :id="`claims-${g.id}`" class="pn-note-head">
            {{ g.title }} <span class="count">{{ filter ? `${g.items.length} of ${g.all}` : g.all }}</span>
          </h3>
          <ol v-if="g.items.length" class="rows">
            <li v-for="c in g.items" :key="c.nodeId">
              <ClaimCard :claim="c" :open="openId === c.nodeId" :current="current === c.nodeId" :who="who" @toggle="toggle(c)" @span="(id, quote) => emit('span', id, quote)" />
            </li>
          </ol>
          <p v-else-if="filter" class="quiet">No {{ g.id === 'claims' ? 'claim' : 'contribution' }} here is {{ SUPPORT[filter].toLowerCase() }}.</p>
        </section>
      </div>

      <footer v-if="map" class="foot">
        <h3 class="pn-label">What this map is not</h3>
        <ul class="caveats">
          <li v-for="c in map.caveats" :key="c">{{ c }}</li>
        </ul>
        <p>A claim it misses? <PButton size="sm" variant="ghost" icon="chat" @click="emit('ask')">Ask the paper</PButton></p>
      </footer>
    </template>
  </div>
</template>

<style scoped>
.claims-panel {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  min-width: 0;
}

.slip {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-radius: var(--pn-radius);
  background: var(--pn-pencil-ground);
}

.lede {
  margin: 0;
  color: var(--pn-pencil-text);
  font-size: var(--pn-text-xs);
  line-height: 1.4;
}

.tally {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

/* The grades in proportion, in the same three pencil fills as each claim's mark. */
.bar {
  display: flex;
  gap: 3px;
  height: 8px;
}

.seg {
  flex-basis: 0;
  min-width: 8px;
  border: 1.5px solid var(--pn-graphite);
  border-radius: 2px;
}

.seg.held {
  background: var(--pn-graphite);
}

.seg.thin {
  background: var(--pn-hatch-fine);
}

.seg.open {
  border-style: dashed;
}

.keys {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-1);
  margin-left: calc(-1 * var(--pn-space-2));
}

.key {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px var(--pn-space-2);
  border: 1px solid transparent;
  border-radius: var(--pn-radius);
  background: none;
  color: var(--pn-text-muted);
  font: 400 var(--pn-text-xs) / 1.4 var(--pn-font);
  cursor: pointer;
}

.key .n {
  color: var(--pn-text);
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}

.key:hover:not(:disabled) {
  background: var(--pn-pencil-ground);
}

/* A filter you set is yours: ink. */
.key[aria-pressed='true'] {
  border-color: var(--pn-ink);
  color: var(--pn-text);
}

.key:disabled {
  opacity: 0.5;
  cursor: default;
}

.note {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  --note-gutter: var(--pn-space-3);
}

.part {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  min-width: 0;
}

.part > .pn-note-head {
  margin: 0 0 2px;
}

.count {
  color: var(--pn-text-faint);
  font: 400 var(--pn-text-xs) / 1 var(--pn-font-mono);
  font-style: normal;
}

.rows {
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 0;
  list-style: none;
}

.quiet {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.foot {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  padding-top: var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.45;
}

.foot .pn-label {
  margin: 0;
}

.caveats {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 0 0 var(--pn-space-1);
  padding-left: var(--pn-space-4);
}

.foot p {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-1);
  margin: 0;
}
</style>
