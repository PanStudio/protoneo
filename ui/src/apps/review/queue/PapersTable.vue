<script setup lang="ts">
import POwn from '../../../kernel/ui/POwn.vue'
import PProgress from '../../../kernel/ui/PProgress.vue'
import PScoreStrip from '../../../kernel/ui/PScoreStrip.vue'
import PVirtualList from '../../../kernel/ui/PVirtualList.vue'
import type { QueueItem } from './format'
import { ownership, scoreSummary, stageSummary, type PaperDetails, type PaperRow } from './papers'
import QueueAction from './QueueAction.vue'

defineProps<{ items: PaperRow[]; details: Record<string, PaperDetails>; errors: Record<string, string>; acting?: string | null }>()
defineEmits<{ start: [item: QueueItem]; retry: [item: QueueItem] }>()
</script>

<template>
  <PVirtualList
    :items="items"
    mode="table"
    table-class="pn-table pn-table--stack papers"
    :colspan="6"
    :estimate-size="68"
    :key-of="(item) => item.submission_id"
  >
    <template #head>
      <tr><th>Paper</th><th>Stage</th><th>Panel scores</th><th>Open cruxes</th><th>Your review</th><th>Next action</th></tr>
    </template>
    <template #default="{ item }">
      <tr :class="{ waiting: item.needs_you }">
        <td data-label="Paper" class="paper">
          <RouterLink class="title" :to="item.job_id ? `/review/jobs/${item.job_id}` : `/review/submissions/${item.submission_id}`">{{ item.title || item.packet_key }}</RouterLink>
          <span v-if="item.track" class="pn-faint detail">{{ item.track }}</span>
          <span v-if="item.error" class="error detail">{{ item.error }}</span>
          <span v-if="item.job_id && errors[item.job_id]" class="error detail" role="status">Record details unavailable: {{ errors[item.job_id] }}</span>
        </td>
        <td data-label="Stage" class="stage">
          <POwn :by="item.needs_you ? 'you' : 'panel'" inline>{{ stageSummary(item) }}</POwn>
          <PProgress v-if="item.runStatus !== 'paused' && ['panel', 'debate', 'drafting', 'preparing'].includes(item.stage)" :label="stageSummary(item).split(' · ').at(-1)!" />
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
          <span v-else class="pn-faint">{{ item.job_id && !details[item.job_id] && !errors[item.job_id] ? 'Loading scores…' : 'No numeric scores' }}</span>
        </td>
        <td data-label="Open cruxes" class="pn-num">
          <span v-if="item.job_id && details[item.job_id]" :class="{ crux: details[item.job_id]!.state.cruxes.length }">{{ details[item.job_id]!.state.cruxes.length }}</span>
          <span v-else class="pn-faint">{{ item.job_id ? 'Not available' : 'Not started' }}</span>
        </td>
        <td data-label="Your review">
          <POwn v-if="item.job_id && details[item.job_id]?.worksheet" by="you" inline>
            {{ ownership(details[item.job_id]!.worksheet!).yours }} of {{ ownership(details[item.job_id]!.worksheet!).total }} yours
          </POwn>
          <span v-else class="pn-faint">{{ item.job_id && details[item.job_id] ? 'No venue form' : 'Not available yet' }}</span>
        </td>
        <td data-label="Next action">
          <QueueAction :item="item" :details="details[item.job_id ?? '']" :busy="acting === item.submission_id" @start="$emit('start', item)" @retry="$emit('retry', item)" />
        </td>
      </tr>
    </template>
  </PVirtualList>
</template>

<style scoped>
.papers { table-layout: fixed; }
.papers th:first-child { width: 28%; }
.papers th:nth-child(2) { width: 22%; }
.paper { overflow-wrap: anywhere; }
.title { color: var(--pn-text); font-size: var(--pn-text-md); font-weight: 600; }
.detail { display: block; margin-top: 6px; font-size: var(--pn-text-xs); }
.stage { font-size: var(--pn-text-xs); }
.stage :deep(.pn-progress) { margin-top: 10px; }
.stage :deep(.pn-progress .line) { display: none; }
.waiting .title { text-decoration: underline; text-underline-offset: 4px; }
.error { color: var(--pn-danger); }
.crux { color: var(--pn-signal); font-weight: 600; }
@media (max-width: 1000px) and (min-width: 601px) {
  .papers { table-layout: auto; }
  .papers th:first-child, .papers th:nth-child(2) { width: auto; }
}
@media (max-width: 600px) {
  .papers, .papers td { width: 100%; }
}
</style>
