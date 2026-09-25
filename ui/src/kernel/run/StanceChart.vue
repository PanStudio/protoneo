<script setup lang="ts">
// Stance trajectories: one small chart per criterion, one line per
// participant. The x axis is the ledger sequence, so a step in a line is the
// moment a participant changed position. d3 computes scales and paths; Vue
// renders the SVG.
import { curveStepAfter, line, scaleLinear } from 'd3'
import { computed } from 'vue'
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

const PHASE_SHORT: Record<string, string> = { 'moderated debate': 'debate', independent: 'independent', synthesize: 'synthesis' }
function shortPhase(label: string): string {
  return PHASE_SHORT[label] ?? label
}

const charted = computed(() => props.trajectories.filter((t) => t.axis !== null))
const uncharted = computed(() => props.trajectories.filter((t) => t.axis === null))
const hasStances = computed(() => props.trajectories.some((t) => t.series.length > 0))
const legend = computed(() => {
  const seen = new Map<string, string>()
  for (const t of props.trajectories) for (const s of t.series) if (!seen.has(s.participantId)) seen.set(s.participantId, s.label)
  return [...seen].map(([participantId, label]) => ({ participantId, label }))
})

const x = computed(() =>
  scaleLinear()
    .domain([0, Math.max(props.maxSeq, 1)])
    .range([M.left, W - M.right]),
)
const xTicks = computed(() => x.value.ticks(5).filter(Number.isInteger))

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
  if (t.axis!.ticks.length > 0) return t.axis!.ticks.map((tick) => ({ y: y(tick.y), label: tick.label }))
  return y.ticks(4).map((v) => ({ y: y(v), label: String(v) }))
}

function path(t: CriterionTrajectory, points: readonly StancePoint[]): string {
  if (!t.axis!.ordered || points.length === 0) return ''
  const y = yScale(t)
  const last = points[points.length - 1]!
  const extended = [...points, { ...last, seq: Math.max(props.maxSeq, last.seq) }]
  return (
    line<StancePoint>()
      .x((p) => x.value(p.seq))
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
    <p v-else-if="!hasStances" class="pn-muted">No stances recorded yet.</p>
    <div v-for="t in charted" :key="t.criterion.criterionId" class="chart">
      <h3>{{ t.criterion.title }}</h3>
      <svg :viewBox="`0 0 ${W} ${H}`" role="img" :aria-label="`Stance trajectories for ${t.criterion.title}`">
        <g class="grid">
          <line v-for="tick in yTicks(t)" :key="`y${tick.label}`" :x1="M.left" :x2="W - M.right" :y1="tick.y" :y2="tick.y" />
        </g>
        <g class="axis">
          <text v-for="tick in yTicks(t)" :key="`yl${tick.label}`" :x="M.left - 6" :y="tick.y" text-anchor="end" dominant-baseline="middle">
            {{ tick.label }}
          </text>
          <template v-if="!phases?.length">
            <text v-for="tick in xTicks" :key="`x${tick}`" :x="x(tick)" :y="H - 6" text-anchor="middle">{{ tick }}</text>
          </template>
        </g>
        <g v-if="phases?.length" class="phases">
          <template v-for="(ph, i) in phases" :key="ph.label + i">
            <rect :x="x(ph.from)" :y="M.top" :width="Math.max(0, x(ph.to) - x(ph.from))" :height="H - M.top - M.bottom" :class="{ odd: i % 2 === 1 }" />
            <text v-if="x(ph.to) - x(ph.from) >= 36" :x="(x(ph.from) + x(ph.to)) / 2" :y="H - 6" text-anchor="middle">
              {{ shortPhase(ph.label) }}
            </text>
          </template>
        </g>
        <g v-for="s in t.series" :key="s.participantId" :style="{ color: roster.color(s.participantId) }">
          <path :d="path(t, s.points)" class="line" />
          <circle v-for="p in s.points" :key="p.eventId" :cx="x(p.seq)" :cy="yScale(t)(p.y)" :r="radius(p)" class="point">
            <title>{{ tooltip(s.label, p) }}</title>
          </circle>
        </g>
      </svg>
      <p v-if="t.offScale > 0" class="pn-muted note">{{ t.offScale }} stance values were outside the scale and are not plotted.</p>
    </div>
    <div v-for="t in uncharted" :key="t.criterion.criterionId" class="chart">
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
