<script setup lang="ts">
// The queue as a contents page: each paper's own title in the paper's serif,
// then where it stands, what the panel scored, how much of the form is yours,
// and the one next action.
import { useRouter } from 'vue-router'
import PScoreStrip from '../../../kernel/ui/PScoreStrip.vue'
import PVirtualList from '../../../kernel/ui/PVirtualList.vue'
import type { QueueItem } from './format'
import { ownership, scoreSummary, stageSummary, type PaperDetails, type PaperRow } from './papers'
import QueueAction from './QueueAction.vue'
import StageMeter from './StageMeter.vue'

defineProps<{ items: PaperRow[]; details: Record<string, PaperDetails>; errors: Record<string, string>; acting?: string | null }>()
defineEmits<{ start: [item: QueueItem]; retry: [item: QueueItem] }>()

const LIVE = ['panel', 'debate', 'drafting', 'preparing']
const pct = (yours: number, total: number) => `${total ? Math.round((yours / total) * 100) : 0}%`
const router = useRouter()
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
      <tr><th>Paper</th><th>Stage</th><th>Panel scores</th><th>Open cruxes</th><th>Your review</th><th><span class="pn-sr-only">Next action</span></th></tr>
    </template>
    <template #default="{ item }">
      <tr :class="['is-open-row', { waiting: item.needs_you }]" @click="open($event, item)">
        <td data-label="Paper" class="paper">
          <RouterLink class="title pn-source-title" :to="href(item)">{{ item.title || item.packet_key }}</RouterLink>
          <span class="detail pn-faint"><span class="pn-mono">{{ item.program_id }}</span><template v-if="item.track"> · {{ item.track }}</template></span>
          <span v-if="item.error" class="error detail">{{ item.error }}</span>
          <span v-if="item.job_id && errors[item.job_id]" class="error detail" role="status">Record details unavailable: {{ errors[item.job_id] }}</span>
        </td>
        <td data-label="Stage">
          <StageMeter
            :summary="stageSummary(item)"
            :yours="item.needs_you"
            :failed="item.stage === 'failed'"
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
        <td data-label="Open cruxes">
          <template v-if="item.job_id && details[item.job_id]">
            <span v-if="details[item.job_id]!.state.cruxes.length" class="crux"><span class="diamond" aria-hidden="true" />{{ details[item.job_id]!.state.cruxes.length }} open</span>
            <span v-else class="pn-faint none">None</span>
          </template>
          <span v-else class="pn-faint none">{{ item.job_id ? 'Not available' : 'Not started' }}</span>
        </td>
        <td data-label="Your review">
          <div v-if="item.job_id && details[item.job_id]?.worksheet" class="own">
            <span class="own-words"><b class="pn-num">{{ ownership(details[item.job_id]!.worksheet!).yours }}</b> of {{ ownership(details[item.job_id]!.worksheet!).total }} yours</span>
            <span class="own-bar" aria-hidden="true"><span :style="{ width: pct(ownership(details[item.job_id]!.worksheet!).yours, ownership(details[item.job_id]!.worksheet!).total) }" /></span>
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
.queue :deep(.papers th:first-child) { width: 40%; }
.queue :deep(.papers th:nth-child(2)) { width: 13%; }
.queue :deep(.papers th:nth-child(3)) { width: 12%; }
.queue :deep(.papers th:nth-child(4)) { width: 9%; }
.queue :deep(.papers th:nth-child(5)) { width: 11%; }
.queue :deep(.papers td) { padding-block: var(--pn-row-y); vertical-align: top; }
.queue :deep(.papers tbody tr) { transition: background var(--pn-dur-1) var(--pn-ease); }

.paper { overflow-wrap: anywhere; padding-right: var(--pn-space-5); }
.title { display: block; color: var(--pn-text); font-size: var(--pn-row-title); line-height: 1.22; letter-spacing: -0.006em; text-wrap: pretty; }
.title:hover { text-decoration: none; color: var(--pn-ink); }
.detail { display: block; margin-top: 7px; font-size: 12.5px; }
.detail .pn-mono { font-size: 12px; }
.none { font-size: var(--pn-text-sm); }
.error { color: var(--pn-danger); }

.crux { display: inline-flex; align-items: center; gap: 7px; font-size: var(--pn-text-sm); font-weight: 550; color: var(--pn-text); white-space: nowrap; }
.diamond { width: 7px; height: 7px; background: var(--pn-signal); transform: rotate(45deg); }

/* Ownership as ink: the solid run is yours, the hatched rest is still the panel's draft. */
.own { display: flex; flex-direction: column; gap: 7px; max-width: 132px; }
.own-words { font-size: var(--pn-text-sm); color: var(--pn-text-muted); white-space: nowrap; }
.own-words b { font-weight: 550; color: var(--pn-text); }
.own-bar { display: block; height: 4px; border-radius: 1px; background: var(--pn-hatch); background-size: 7.07px 7.07px; overflow: hidden; }
.own-bar span { display: block; height: 100%; background: var(--pn-own-you); }

.act { text-align: right; white-space: nowrap; }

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
  .act { text-align: left; }
  .own, .none { max-width: none; }
}
</style>
