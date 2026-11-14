<script setup lang="ts">
// The queue as a ledger: each entry numbered in the margin, the paper's own
// title in the paper's serif, then where it stands, what the panel scored, how
// much of the form is yours, and the one next action. Columns share a first
// baseline. A row under the pointer or focus glances at the paper's state in
// the line under its title, in place, so nothing moves.
import { useRouter } from 'vue-router'
import PIcon from '../../../kernel/ui/PIcon.vue'
import PScoreStrip from '../../../kernel/ui/PScoreStrip.vue'
import PVirtualList from '../../../kernel/ui/PVirtualList.vue'
import type { QueueItem } from './format'
import { cruxTally, ownership, paperGlance, scoreSummary, signatureWords, stageSummary, stoppedWords, type PaperDetails, type PaperRow } from './papers'
import QueueAction from './QueueAction.vue'
import StageMeter from './StageMeter.vue'

const props = defineProps<{
  items: PaperRow[]; details: Record<string, PaperDetails>; errors: Record<string, string>; acting?: string | null
  /** Program names by id; rows from several programs share one ledger. */
  names?: ReadonlyMap<string, string>
}>()
defineEmits<{ start: [item: QueueItem]; retry: [item: QueueItem] }>()

const LIVE = ['panel', 'debate', 'drafting', 'preparing']
const pct = (yours: number, total: number) => `${total ? Math.round((yours / total) * 100) : 0}%`
const folio = (index: number) => String(index + 1).padStart(2, '0')
const router = useRouter()
const signature = (item: PaperRow) => signatureWords(props.details[item.job_id ?? '']?.worksheet ?? null)
const href = (item: PaperRow) => (item.job_id ? `/review/jobs/${item.job_id}` : `/review/submissions/${item.submission_id}`)
// The whole row opens the paper; its own links and buttons keep their jobs.
function open(event: MouseEvent, item: PaperRow): void {
  if ((event.target as HTMLElement).closest('a, button, input, select') || window.getSelection()?.toString()) return
  void router.push(href(item))
}
</script>

<template>
  <div class="queue">
  <PVirtualList
    :items="items"
    mode="table"
    table-class="pn-table pn-table--stack papers"
    :colspan="6"
    :estimate-size="84"
    :key-of="(item) => item.submission_id"
  >
    <template #head>
      <tr><th>Paper</th><th>Stage</th><th>Panel scores</th><th class="num">Open cruxes</th><th>Your review</th><th><span class="pn-sr-only">Next action</span></th></tr>
    </template>
    <template #default="{ item, index }">
      <tr :class="['is-open-row', 'entry', { waiting: item.needs_you }]" @click="open($event, item)">
        <td data-label="Paper" class="paper">
          <div class="head">
            <span class="no" aria-hidden="true">{{ folio(index) }}</span>
            <RouterLink class="title pn-source-title" :to="href(item)">{{ item.title || item.packet_key }}</RouterLink>
            <span class="sub">
              <span class="where pn-faint">{{ names?.get(item.program_id) ?? item.program_id }}<template v-if="item.track"> · {{ item.track }}</template></span>
              <span class="glance">{{ paperGlance(item) }}</span>
            </span>
          </div>
          <span v-if="item.job_id && errors[item.job_id]" class="error detail" role="status">Record details unavailable: {{ errors[item.job_id] }}</span>
        </td>
        <td data-label="Stage" :title="item.stage === 'failed' && item.error ? item.error : undefined">
          <StageMeter
            :summary="item.stage === 'failed' ? stoppedWords(item) : stageSummary(item)"
            :yours="item.needs_you"
            :failed="item.stage === 'failed'"
            :finished="item.stage === 'exported'"
            :live="item.runStatus !== 'paused' && LIVE.includes(item.stage)"
          />
        </td>
        <td data-label="Panel scores">
          <PScoreStrip
            v-if="scoreSummary(item, details[item.job_id ?? '']).available"
            :min="scoreSummary(item, details[item.job_id ?? '']).min!"
            :max="scoreSummary(item, details[item.job_id ?? '']).max!"
            :values="scoreSummary(item, details[item.job_id ?? '']).values"
            :mine="scoreSummary(item, details[item.job_id ?? '']).mine"
            :label="scoreSummary(item, details[item.job_id ?? '']).label" micro
          />
          <span v-else class="pn-faint none">{{ item.job_id && !details[item.job_id] && !errors[item.job_id] ? 'Loading scores…' : 'No numeric scores' }}</span>
        </td>
        <td data-label="Open cruxes" class="num">
          <template v-if="item.job_id && details[item.job_id]">
            <span v-if="cruxTally(details[item.job_id]!).open" class="crux"><span class="diamond" aria-hidden="true" />{{ cruxTally(details[item.job_id]!).open }} open</span>
            <span v-else-if="cruxTally(details[item.job_id]!).ruled" class="crux settled"><span class="diamond" aria-hidden="true" />None open</span>
            <span v-else class="pn-faint none">None</span>
            <span v-if="cruxTally(details[item.job_id]!).ruled" class="ruled">{{ cruxTally(details[item.job_id]!).ruled }} ruled by you</span>
          </template>
          <span v-else class="pn-faint none">{{ item.job_id ? 'Not available' : 'Not started' }}</span>
        </td>
        <td data-label="Your review">
          <div v-if="item.job_id && details[item.job_id]?.worksheet" class="own">
            <span class="own-words"><b class="pn-num">{{ ownership(details[item.job_id]!.worksheet!).yours }}</b> of {{ ownership(details[item.job_id]!.worksheet!).total }} yours</span>
            <span class="own-bar" aria-hidden="true"><span :style="{ width: pct(ownership(details[item.job_id]!.worksheet!).yours, ownership(details[item.job_id]!.worksheet!).total) }" /></span>
            <span v-if="signature(item)" :class="['sig', { stale: !signature(item)!.current }]"><PIcon :name="signature(item)!.current ? 'check' : 'edit'" :size="12" />{{ signature(item)!.text }}</span>
          </div>
          <span v-else class="pn-faint none">{{ item.job_id && details[item.job_id] ? 'No venue form' : 'Not available yet' }}</span>
        </td>
        <td data-label="Next action" class="act">
          <QueueAction :item="item" :details="details[item.job_id ?? '']" :busy="acting === item.submission_id" @start="$emit('start', item)" @retry="$emit('retry', item)" />
        </td>
      </tr>
    </template>
  </PVirtualList>
  </div>
</template>

<style scoped>
.queue :deep(.papers) { table-layout: fixed; width: calc(100% + 2 * var(--pn-space-3)); margin-inline: calc(-1 * var(--pn-space-3)); }
.queue :deep(.papers tbody tr) { cursor: pointer; }
/* The paper takes what the readings leave; the action keeps room for its longest label. */
.queue :deep(.papers th:nth-child(2)) { width: 14%; }
.queue :deep(.papers th:nth-child(3)) { width: 12%; }
.queue :deep(.papers th:nth-child(4)) { width: 9%; }
.queue :deep(.papers th:nth-child(5)) { width: 12%; }
.queue :deep(.papers th:nth-child(6)) { width: calc(11.5rem * var(--pn-scale)); }
.queue :deep(.papers th.num), .queue :deep(.papers td.num) { text-align: right; }
/* A ledger line: tighter than a card list, every column on the title's first baseline. */
.queue :deep(.papers td) { padding-block: calc(var(--pn-row-y) * 0.72); vertical-align: baseline; }
.queue :deep(.papers tbody tr) { transition: background var(--pn-dur-1) var(--pn-ease); }

.paper { overflow-wrap: anywhere; padding-right: var(--pn-space-5); }
/* The entry number hangs in the margin; the title and its line set beside it. */
.head { display: grid; grid-template-columns: 2.4ch minmax(0, 1fr); column-gap: 10px; align-items: baseline; }
.no { color: var(--pn-text-faint); font: 400 11px / 1 var(--pn-font-mono); font-variant-numeric: tabular-nums; transition: color var(--pn-dur-1) var(--pn-ease); }
.title {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  color: var(--pn-text);
  font-size: min(var(--pn-row-title), calc(var(--pn-text-md) * 1.14));
  line-height: 1.24;
  letter-spacing: -0.004em;
  text-wrap: pretty;
}
.title:hover { text-decoration: none; color: var(--pn-ink); }
/* Where it came from, and on a glance, where it stands: two lines in one place. */
.sub { grid-column: 2; display: grid; margin-top: 5px; font-size: 12.5px; line-height: 1.35; }
.where, .glance {
  grid-area: 1 / 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  transition: opacity var(--pn-dur-2) var(--pn-ease), transform var(--pn-dur-2) var(--pn-ease-out);
}
.glance { opacity: 0; transform: translateY(4px); color: var(--pn-text-muted); }
.entry:is(:hover, :focus-within) .where { opacity: 0; transform: translateY(-4px); }
.entry:is(:hover, :focus-within) .glance { opacity: 1; transform: none; }
.entry:is(:hover, :focus-within) .no { color: var(--pn-ink); }
@media (hover: none) {
  .glance { grid-area: 2 / 1; margin-top: 2px; opacity: 1; transform: none; }
  .entry:is(:hover, :focus-within) .where { opacity: 1; transform: none; }
}
.detail { display: block; grid-column: 2; margin-top: 7px; font-size: 12.5px; }
.none { font-size: var(--pn-text-sm); }
.error { color: var(--pn-danger); }

.crux { display: inline-flex; align-items: baseline; gap: 7px; font-size: var(--pn-text-sm); font-weight: 550; font-variant-numeric: tabular-nums; color: var(--pn-text); white-space: nowrap; }
.diamond { align-self: center; width: 7px; height: 7px; background: var(--pn-signal); transform: rotate(45deg); }
.settled { font-weight: 450; color: var(--pn-text-muted); }
.settled .diamond { background: none; box-shadow: inset 0 0 0 1.5px var(--pn-ink); }
.ruled { display: block; margin-top: 2px; font-size: var(--pn-text-xs); color: var(--pn-text-faint); font-variant-numeric: tabular-nums; white-space: nowrap; }

/* Ownership as ink: the solid run is yours, the hatched rest is still the panel's draft. */
.own { display: flex; flex-direction: column; gap: 7px; max-width: 132px; }
.own-words { font-size: var(--pn-text-sm); color: var(--pn-text-muted); white-space: nowrap; font-variant-numeric: tabular-nums; }
.own-words b { font-weight: 550; color: var(--pn-text); }
.own-bar { display: block; height: 4px; border-radius: 1px; background: var(--pn-hatch); background-size: 7.07px 7.07px; overflow: hidden; }
.own-bar span { display: block; height: 100%; background: var(--pn-own-you); }
/* Signed, the row says so in ink; changed since, in the signal that asks you back. */
.sig { display: inline-flex; align-items: center; gap: 5px; margin-top: -2px; font-size: var(--pn-text-xs); font-weight: 550; color: var(--pn-ink); white-space: nowrap; font-variant-numeric: tabular-nums; }
.sig.stale { color: var(--pn-signal); }

.act { text-align: right; white-space: nowrap; }
.queue :deep(.papers td.act) { vertical-align: middle; }

/* A narrow sheet (tablet, or a laptop with the sidebar open): the title takes its own line and the
   five readings sit under it, each named, so the serif title never wraps a word a line. */
.queue { container: papers / inline-size; }
@media (min-width: 601px) {
  @container papers (max-width: 1000px) {
    .queue :deep(.papers), .queue :deep(.papers tbody) { display: block; width: 100%; }
    .queue :deep(.papers thead) { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
    .queue :deep(.papers tbody tr) {
      display: grid;
      grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr) minmax(0, 0.8fr) minmax(0, 1fr) auto;
      gap: 10px var(--pn-space-4);
      padding: var(--pn-row-y) var(--pn-space-3);
      border-bottom: 1px solid var(--pn-border);
    }
    .queue :deep(.papers tbody tr:hover) { background: var(--pn-surface); box-shadow: inset 2px 0 0 var(--pn-ink); }
    .queue :deep(.papers tbody tr:hover td) { background: none; box-shadow: none; }
    .queue :deep(.papers tbody tr:last-child) { border-bottom: 0; }
    .queue :deep(.papers td) { display: block; padding: 0; border: 0; min-width: 0; }
    .queue :deep(.papers td.paper), .queue :deep(.papers .spacer td) { grid-column: 1 / -1; }
    .queue :deep(.papers td:not(.paper):not(.act))::before {
      content: attr(data-label);
      display: block;
      margin-bottom: 6px;
      font-size: var(--pn-label-size);
      font-weight: 550;
      color: var(--pn-text-faint);
    }
    .queue :deep(.papers td.num) { text-align: left; }
    .paper { padding-right: 0; }
    .act { align-self: center; }
  }
}
/* A phone: the title, then the four readings two by two, then the action. */
@media (max-width: 600px) {
  .queue :deep(.papers), .queue :deep(.papers td) { width: 100%; }
  .queue :deep(.papers tbody tr) { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 10px var(--pn-space-4); padding: var(--pn-row-y) var(--pn-space-3); }
  .queue :deep(.papers td) { padding: 0; }
  .queue :deep(.papers td.paper), .queue :deep(.papers td.act), .queue :deep(.papers .spacer td) { grid-column: 1 / -1; }
  .queue :deep(.papers td.act::before), .queue :deep(.papers td.paper::before) { display: none; }
  .queue :deep(.papers td.num) { text-align: left; }
  .act { text-align: left; }
  .own, .none { max-width: none; }
}
</style>
