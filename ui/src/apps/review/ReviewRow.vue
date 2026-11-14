<script setup lang="ts">
// One review on the All reviews ledger: the paper and its program, the panel's
// decisions in pencil, and where the job stands. A finished panel's row also
// says where your review stands: signed, changed since, or how much is yours.
import { computed } from 'vue'
import { cellLabel, fullLabel } from '../../kernel/record/label'
import PIcon from '../../kernel/ui/PIcon.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { formatWhen } from '../../kernel/ui/status'
import type { Job } from './api'
import { jobStatus, jobWords, roleLabel } from './format'
import { ownership, signatureWords } from './queue/papers'
import type { Worksheet } from './worksheet/api'

type Scale = { min?: number | null; max?: number | null } | undefined

const props = defineProps<{
  job: Job
  group: string
  program: string
  scale: (criterionId: string) => Scale
  /** The review form's standing once read; null when the program has none. */
  sheet?: Worksheet | null
}>()

const started = (iso: string) => formatWhen(iso).replace(/^(Today|Yesterday)/, (w) => w.toLowerCase())
const signature = computed(() => signatureWords(props.sheet ?? null))
const own = computed(() => (props.sheet && !signature.value ? ownership(props.sheet) : null))
</script>

<template>
  <li :class="['row', 'pn-open-row', { yours: group === 'yours' }]">
    <div class="what">
      <RouterLink class="title pn-source-title pn-cover" :to="{ name: 'review-job', params: { jobId: job.jobId } }">{{ job.title }}</RouterLink>
      <p class="meta">
        <span>{{ program }}</span>
        <span>{{ roleLabel(job.role) }}</span>
        <span v-if="job.createdAt">Started {{ started(job.createdAt) }}</span>
      </p>
    </div>
    <div class="panel" role="group" :aria-label="`Panel decisions on ${job.title}`">
      <template v-if="job.decisions.length">
        <span class="cells">
          <PScoreCell v-for="d in job.decisions" :key="d.criterionId" :value="d.value" :min="scale(d.criterionId)?.min ?? undefined" :max="scale(d.criterionId)?.max ?? undefined" size="sm" :title="d.title" />
        </span>
        <span v-if="job.decisions[0]?.label" class="lbl" :title="fullLabel(job.decisions[0].label)">{{ cellLabel(job.decisions[0].label, job.decisions[0].value) }}</span>
      </template>
      <span v-else class="none">{{ group === 'stopped' ? 'No decisions' : 'No decisions yet' }}</span>
    </div>
    <div class="state">
      <PWorking v-if="group === 'panel'" inline :label="jobStatus(job).label" :state="jobStatus(job).label === 'Queued' ? 'queued' : 'working'" />
      <PStatus v-else wrap :status="jobWords(job).status" :label="jobWords(job).label" />
      <span v-if="signature" :class="['sig', { stale: !signature.current }]"><PIcon :name="signature.current ? 'check' : 'edit'" :size="12" />{{ signature.text }}</span>
      <span v-else-if="own" class="own"><b class="pn-num">{{ own.yours }}</b> of {{ own.total }} yours</span>
    </div>
    <PIcon name="right" :size="16" class="pn-chev" />
  </li>
</template>

<style scoped>
.what {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.title {
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  line-height: 1.3;
  text-wrap: pretty;
  overflow-wrap: anywhere;
}

.title:hover {
  text-decoration: none;
  color: var(--pn-accent);
}

.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 2px var(--pn-space-3);
  margin: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.meta > span + span::before {
  content: '·';
  margin-right: var(--pn-space-3);
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding-top: 2px;
}

.cells {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
}

.lbl {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--pn-text-sm);
  color: var(--pn-pencil-text);
}

.none {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.state {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  padding-top: 4px;
  font-size: var(--pn-text-sm);
}

/* Your review, as Papers says it: signed in ink, changed since in the signal that asks you back. */
.sig {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: var(--pn-text-xs);
  font-weight: 550;
  color: var(--pn-ink);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.sig.stale {
  color: var(--pn-signal);
}

.own {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.own b {
  color: var(--pn-ink);
  font-weight: 600;
}

.pn-chev {
  align-self: center;
}

@container reviews (max-width: 760px) {
  .what {
    grid-column: 1 / -1;
  }

  .panel {
    grid-column: 1;
    flex-direction: row;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px var(--pn-space-3);
    padding-top: 0;
  }

  .state {
    grid-column: 2;
    align-items: flex-end;
    justify-self: end;
    align-self: center;
    padding-top: 0;
  }

  .pn-chev {
    display: none;
  }

  .lbl {
    white-space: normal;
  }
}
</style>
