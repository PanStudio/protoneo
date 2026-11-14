<script setup lang="ts">
// The line over the paper's title: the review's state, your role, the program
// and when, then the panel's size and how long it took, which come with the run
// and so join at the end, moving nothing. Short of room the extra facts go
// first, then the program's name gives way; the state and your role are never cut.
import { computed } from 'vue'
import { stopReasonText } from '../../../kernel/run/display'
import type { RunStore } from '../../../kernel/stores/run'
import PStatus from '../../../kernel/ui/PStatus.vue'
import { formatDuration, formatWhen } from '../../../kernel/ui/status'
import type { Job } from '../api'
import { scoringSeats } from '../chair/model'
import { jobStatus, roleLabel } from '../format'
import { ranFor } from './route'

const props = defineProps<{ job: Job | null; run: RunStore | null; program: string }>()

const state = computed(() => (props.job ? jobStatus(props.job) : null))
const took = computed(() => ranFor(props.run?.run))
const tookTitle = computed(() => {
  const model = Number(props.run?.run?.usage.wall_seconds)
  return Number.isFinite(model) && model > 0 ? `From start to finish. The panel's turns took ${formatDuration(model)} between them.` : 'From start to finish'
})
// The seats that score, as the Seats tab counts them; the chair and the synthesizer are not seats.
const seats = computed(() => (props.run ? scoringSeats(props.run.participants).length : 0))
</script>

<template>
  <p class="facts">
    <span v-if="!job || !state" class="pn-faint">Opening the review</span>
    <template v-else>
      <PStatus :status="state.status" :label="state.label" />
      <span v-if="job.stopReason && job.runStatus !== 'completed'" class="pn-faint">{{ stopReasonText(job.stopReason) }}</span>
      <span>{{ roleLabel(job.role) }}</span>
      <span v-if="program" class="program" :title="program">{{ program }}</span>
      <span class="more">{{ formatWhen(job.createdAt) }}</span>
      <span v-if="seats" class="more">{{ seats }} {{ seats === 1 ? 'panelist' : 'panelists' }}</span>
      <span v-if="took" class="more" :title="tookTitle">Took {{ formatDuration(took) }}</span>
    </template>
  </p>
</template>

<style scoped>
.facts {
  container: facts / inline-size;
  display: flex;
  align-items: center;
  column-gap: var(--pn-space-3);
  min-width: 0;
  overflow: hidden;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  letter-spacing: 0.012em;
  line-height: 1.5;
  white-space: nowrap;
}

.facts > * {
  flex: none;
}

.facts > * + *::before {
  content: '·';
  margin-right: var(--pn-space-3);
  color: var(--pn-text-faint);
}

.program {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  color: var(--pn-text);
  font-weight: 600;
  text-overflow: ellipsis;
}

@container facts (max-width: 600px) {
  .more {
    display: none;
  }
}
</style>
