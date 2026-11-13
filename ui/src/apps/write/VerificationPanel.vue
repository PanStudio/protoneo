<script setup lang="ts">
// Checking an edit again: a review panel reads the edited manuscript and scores
// it, and the scores sit beside the ones the manuscript had before. Only the
// criteria both reviews share are compared; other scores have no common scale.
import { computed, ref } from 'vue'
import { runWords } from '../../kernel/run/display'
import PButton from '../../kernel/ui/PButton.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import PWorking from '../../kernel/ui/PWorking.vue'
import { matchingScores } from './comparison'
import { useWriteStore, type WriteSession, type WriteTurn } from './store'

const props = defineProps<{ session: WriteSession; turn: WriteTurn }>()
const emit = defineEmits<{ close: [] }>()
const write = useWriteStore()
const program = ref<'self_check' | 'advisor_feedback'>('self_check')
const failure = ref<string | null>(null)
const starting = ref(false)

const link = computed(() => write.verifications.find((item) => item.turn_id === props.turn.turn_id) ?? null)
const origin = computed(() => write.reviewJobs.find((item) => item.run_id === props.session.origin_review_run_id) ?? null)
const revised = computed(() => write.reviewJobs.find((item) => item.run_id === link.value?.review_run_id) ?? null)
const scores = computed(() => matchingScores(origin.value, revised.value))
const stopped = computed(() => revised.value?.run_status === 'failed' || revised.value?.run_status === 'cancelled')
const stopSay = computed(() => {
  const r = revised.value
  const why = r ? runWords(r.run_status, r.run_error, r.stop_reason).sentence : undefined
  return why
    ? `No score: ${why.charAt(0).toLowerCase()}${why.slice(1)} Open it to read the turns, or check it again.`
    : 'The review stopped before it scored the edit. Open it to read the turns, or check it again.'
})

async function verify(): Promise<void> {
  failure.value = null
  starting.value = true
  try {
    await write.verify(props.turn.turn_id, program.value)
    await write.loadReviewJobs()
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    starting.value = false
  }
}
</script>

<template>
  <section class="check" :aria-label="`Checking this edit again`">
    <template v-if="link">
      <p class="head">
        <span class="pn-label">Checked again</span>
        <RouterLink v-if="revised" :to="{ name: 'review-job', params: { jobId: revised.job_id } }">{{ revised.title }}</RouterLink>
        <RouterLink v-else :to="{ name: 'run', params: { runId: link.review_run_id } }" class="pn-mono">{{ link.review_run_id }}</RouterLink>
        <PStatus v-if="stopped" status="failed" label="Stopped" />
      </p>
      <p v-if="stopped" class="say">{{ stopSay }}</p>
      <PWorking v-else-if="!revised?.decisions.length" inline label="The panel is reading the edited manuscript" :since="link.created_at" />
      <p v-else-if="!session.origin_review_run_id" class="say">This session began from your own instructions, so there is no earlier score to set beside it.</p>
      <p v-else-if="!scores.length" class="say">The two reviews share no criterion, so their scores are not compared.</p>
      <ul v-else class="scores" aria-label="Scores before and after this edit">
        <li v-for="row in scores" :key="row.criterionId">
          <span class="crit">{{ row.title }}</span>
          <PScoreCell :value="row.before" size="sm" :title="`${row.title} before the edit`" />
          <span class="arrow" aria-hidden="true">→</span>
          <PScoreCell :value="row.after" size="sm" :title="`${row.title} after the edit`" />
        </li>
      </ul>
    </template>
    <p v-else class="say">A review panel reads the edited manuscript and scores it; the scores sit beside the earlier ones.</p>
    <div v-if="!link || stopped" class="ask">
      <select v-model="program" class="pn-input" aria-label="Review program for the check">
        <option value="self_check">Self check</option>
        <option value="advisor_feedback">Advisor feedback</option>
      </select>
      <PButton size="sm" icon="play" :loading="starting" @click="verify">{{ link ? 'Check it again' : 'Start the review' }}</PButton>
      <PButton v-if="!link" size="sm" variant="ghost" @click="emit('close')">Not now</PButton>
    </div>
    <p v-if="failure" class="fail" role="alert">{{ failure }}</p>
  </section>
</template>

<style scoped>
.check {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.say {
  margin: 0;
  color: var(--pn-text-muted);
}

.ask {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

.ask select {
  width: auto;
  min-height: 32px;
  padding-block: 4px;
  font-size: var(--pn-text-sm);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px var(--pn-space-2);
  margin: 0;
}

.scores {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2) var(--pn-space-5);
  margin: 0;
  padding: 0;
  list-style: none;
}

.scores li {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.crit {
  margin-right: 2px;
}

.arrow {
  color: var(--pn-text-faint);
}

.fail {
  margin: 0;
  color: var(--pn-danger);
}
</style>
