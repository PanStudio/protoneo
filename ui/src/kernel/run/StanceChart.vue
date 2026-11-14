<script setup lang="ts">
// Stance trajectories: one small chart per criterion, one line per
// participant. The x axis is the ledger sequence, so a step in a line is the
// moment a participant changed position. d3 computes scales and paths; Vue
// renders the SVG.
import { curveStepAfter, line, scaleLinear } from 'd3'
import { computed } from 'vue'
import { fullLabel, quietCaps, shortLabel } from '../record/label'
import { formatValue } from './adapters'
import type { Roster } from './display'
import type { CriterionTrajectory, StancePoint } from './stances'

const props = defineProps<{
  trajectories: readonly CriterionTrajectory[]
  roster: Roster
  /** Last ledger seq, so every line extends to "now". */
  maxSeq: number
  /** Protocol phases as ledger seq ranges; drawn as labelled bands instead of seq ticks. */
  phases?: readonly { label: string; from: number; to: number }[]
}>()

const W = 320
const H = 118
const M = { top: 8, right: 8, bottom: 20, left: 72 }
/** Level labels longer than this do not fit the axis; it shows numbers and a key instead. */
const AXIS_CHARS = 10
const NUMERIC_LEFT = 28

const PHASE_SHORT: Record<string, string> = { 'moderated debate': 'debate', independent: 'alone', synthesize: 'synthesis' }
/** Axis text width per character, in viewBox units. */
const CHAR = 7.2
/** A phase's band label: its short name if it fits the band, else its step number. */
function bandLabel(label: string, i: number, width: number): string {
  const word = PHASE_SHORT[label] ?? label
  if (word.length * CHAR <= width - 4) return word
  return width >= 12 ? String(i + 1) : ''
}

const charted = computed(() => props.trajectories.filter((t) => t.axis !== null))
const uncharted = computed(() => props.trajectories.filter((t) => t.axis === null))
const hasStances = computed(() => props.trajectories.some((t) => t.series.length > 0))
const legend = computed(() => {
  const seen = new Map<string, string>()
  for (const t of props.trajectories) for (const s of t.series) if (!seen.has(s.participantId)) seen.set(s.participantId, s.label)
  return [...seen].map(([participantId, label]) => ({ participantId, label }))
})

/** Whether the criterion's level labels move to a key under the chart. */
function keyed(t: CriterionTrajectory): boolean {
  return t.axis!.ticks.some((tick) => tick.label.length > AXIS_CHARS)
}

// Criteria usually share one rubric; its level key shows once, after the last
// chart that uses it, rather than under every chart.
const keySig = (t: CriterionTrajectory) => (keyed(t) ? t.axis!.ticks.map((k) => `${k.y}:${k.label}`).join('|') : '')
const keyAfter = computed(() => {
  const last = new Map<string, string>()
  for (const t of charted.value) if (keySig(t)) last.set(keySig(t), t.criterion.criterionId)
  return new Set(last.values())
})

// "1. Strong reject" next to its own "1" reads twice; the key shows the words.
const levelWords = (label: string) => quietCaps(shortLabel(label).replace(/^\s*\d+\s*[.):-]\s*/, ''))

function left(t: CriterionTrajectory): number {
  if (keyed(t)) return NUMERIC_LEFT
  return t.axis!.ticks.length > 0 ? M.left : NUMERIC_LEFT
}

// With phases, each one gets an equal share of the width and events keep
// their ledger order inside it. Measured in raw ledger seq, the independent
// phase's tool calls and quotes took most of the width and squeezed every
// change of position in the debate into the last sliver.
function x(t: CriterionTrajectory) {
  const lo = left(t)
  const hi = W - M.right
  const ph = props.phases ?? []
  if (ph.length < 2) return scaleLinear().domain([0, Math.max(props.maxSeq, 1)]).range([lo, hi])
  const ends = [ph[0]!.from, ...ph.map((p) => p.to)]
  return scaleLinear()
    .domain(ends)
    .range(ends.map((_, i) => lo + ((hi - lo) * i) / ph.length))
}

const xTicks = computed(() =>
  scaleLinear()
    .domain([0, Math.max(props.maxSeq, 1)])
    .ticks(5)
    .filter(Number.isInteger),
)

function yScale(t: CriterionTrajectory) {
  const axis = t.axis!
  const pad = axis.max === axis.min ? 1 : 0
  return scaleLinear()
    .domain([axis.min - pad, axis.max + pad])
    .range([H - M.bottom, M.top])
    .nice()
}

function yTicks(t: CriterionTrajectory) {
  const y = yScale(t)
  if (t.axis!.ticks.length > 0) return t.axis!.ticks.map((tick) => ({ y: y(tick.y), label: keyed(t) ? formatValue(tick.y) : tick.label }))
  return y.ticks(4).map((v) => ({ y: y(v), label: String(v) }))
}

function path(t: CriterionTrajectory, points: readonly StancePoint[]): string {
  if (!t.axis!.ordered || points.length === 0) return ''
  const y = yScale(t)
  const last = points[points.length - 1]!
  const extended = [...points, { ...last, seq: Math.max(props.maxSeq, last.seq) }]
  return (
    line<StancePoint>()
      .x((p) => x(t)(p.seq))
      .y((p) => y(p.y))
      .curve(curveStepAfter)(extended) ?? ''
  )
}

function radius(p: StancePoint): number {
  return p.confidence === null ? 3.5 : 2.5 + 3 * p.confidence
}

function tooltip(label: string, p: StancePoint): string {
  const confidence = p.confidence === null ? '' : `, confidence ${Math.round(p.confidence * 100)}%`
  return `${label}: ${formatValue(p.value)}${confidence} (${p.eventId})`
}

function current(t: CriterionTrajectory): { label: string; value: string; color: string }[] {
  return t.series.map((s) => ({
    label: s.label,
    value: formatValue(s.points[s.points.length - 1]?.value),
    color: props.roster.color(s.participantId),
  }))
}
</script>

<template>
  <section class="pn-panel" aria-labelledby="stances-heading">
    <h2 id="stances-heading">Positions over the deliberation</h2>
    <p v-if="trajectories.length === 0" class="pn-muted">This run has no criteria.</p>
    <p v-else-if="!hasStances" class="pn-muted">No positions on the record yet. Each seat's line starts when it first takes one.</p>
    <div v-for="t in hasStances ? charted : []" :key="t.criterion.criterionId" class="chart">
      <h3>{{ t.criterion.title }}</h3>
      <svg :viewBox="`0 0 ${W} ${H}`" role="img" :aria-label="`Stance trajectories for ${t.criterion.title}`">
        <g class="grid">
          <line v-for="tick in yTicks(t)" :key="`y${tick.label}`" :x1="left(t)" :x2="W - M.right" :y1="tick.y" :y2="tick.y" />
        </g>
        <g class="axis">
          <text v-for="tick in yTicks(t)" :key="`yl${tick.label}`" :x="left(t) - 6" :y="tick.y" text-anchor="end" dominant-baseline="middle">
            {{ tick.label }}
          </text>
          <template v-if="!phases?.length">
            <text v-for="tick in xTicks" :key="`x${tick}`" :x="x(t)(tick)" :y="H - 6" text-anchor="middle">{{ tick }}</text>
          </template>
        </g>
        <g v-if="phases?.length" class="phases">
          <template v-for="(ph, i) in phases" :key="ph.label + i">
            <rect :x="x(t)(ph.from)" :y="M.top" :width="Math.max(0, x(t)(ph.to) - x(t)(ph.from))" :height="H - M.top - M.bottom" :class="{ odd: i % 2 === 1 }" />
            <text :x="(x(t)(ph.from) + x(t)(ph.to)) / 2" :y="H - 6" text-anchor="middle">
              {{ bandLabel(ph.label, i, x(t)(ph.to) - x(t)(ph.from)) }}
            </text>
          </template>
        </g>
        <g v-for="s in t.series" :key="s.participantId" :style="{ color: roster.color(s.participantId) }">
          <path :d="path(t, s.points)" class="line" />
          <circle v-for="p in s.points" :key="p.eventId" :cx="x(t)(p.seq)" :cy="yScale(t)(p.y)" :r="radius(p)" class="point">
            <title>{{ tooltip(s.label, p) }}</title>
          </circle>
        </g>
      </svg>
      <dl v-if="keyAfter.has(t.criterion.criterionId)" class="levels" aria-label="Levels of the scale">
        <template v-for="tick in t.axis!.ticks" :key="tick.y">
          <dt>{{ formatValue(tick.y) }}</dt>
          <dd :title="fullLabel(tick.label)">{{ levelWords(tick.label) }}</dd>
        </template>
      </dl>
      <p v-if="t.offScale > 0" class="pn-muted note">{{ t.offScale }} stance values were outside the scale and are not plotted.</p>
    </div>
    <div v-for="t in hasStances ? uncharted : []" :key="t.criterion.criterionId" class="chart">
      <h3>{{ t.criterion.title }}</h3>
      <ul class="current">
        <li v-for="row in current(t)" :key="row.label">
          <span class="pn-dot" :style="{ background: row.color }" /> <strong>{{ row.label }}</strong> {{ row.value }}
        </li>
      </ul>
      <p v-if="t.series.length === 0" class="pn-muted note">No stances yet.</p>
    </div>
    <ul v-if="hasStances" class="legend" aria-label="Participants">
      <li v-for="s in legend" :key="s.participantId">
        <span class="pn-dot" :style="{ background: roster.color(s.participantId) }" /> {{ roster.short(s.participantId) }}
      </li>
    </ul>
  </section>
</template>

<style scoped>
.chart {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

h3 {
  font-size: 13px;
  font-weight: 600;
}

svg {
  width: 100%;
  height: auto;
  overflow: visible;
}

.grid line {
  stroke: var(--pn-border);
  stroke-width: 1;
}

.axis text,
.phases text {
  font-size: var(--pn-text-xs);
  fill: var(--pn-text-faint);
  font-family: var(--pn-font);
}

.phases rect {
  fill: transparent;
}

.phases rect.odd {
  fill: var(--pn-surface-muted);
}

.line {
  fill: none;
  stroke: currentColor;
  stroke-width: 2;
  opacity: 0.85;
}

.point {
  fill: currentColor;
  stroke: var(--pn-surface);
  stroke-width: 1;
}

.levels {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 2px 8px;
  margin: 4px 0 0;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.levels dt {
  font-family: var(--pn-font-mono);
  text-align: right;
}

.levels dd {
  margin: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.note {
  font-size: var(--pn-text-xs);
}

.current {
  list-style: none;
  margin: 0;
  padding: 0;
  font-size: 13px;
}

.legend {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3);
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.legend li {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
</style>
