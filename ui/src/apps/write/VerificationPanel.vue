<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import PBadge from '../../kernel/ui/PBadge.vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { matchingScores } from './comparison'
import { useWriteStore, type WriteSession, type WriteTurn } from './store'

const props = defineProps<{ session: WriteSession; turn: WriteTurn }>()
const write = useWriteStore()
const program = ref<'self_check' | 'advisor_feedback'>('self_check')
const failure = ref<string | null>(null)
let timer: ReturnType<typeof setTimeout> | null = null

const link = computed(() => write.verifications.find((item) => item.turn_id === props.turn.turn_id) ?? null)
const origin = computed(() => write.reviewJobs.find((item) => item.run_id === props.session.origin_review_run_id) ?? null)
const revised = computed(() => write.reviewJobs.find((item) => item.run_id === link.value?.review_run_id) ?? null)
const scores = computed(() => matchingScores(origin.value, revised.value))
const changedManuscript = computed(() => props.turn.changed_files.includes(props.session.active_file)
  || (props.session.active_file.endsWith('.tex') && props.turn.changed_files.some((path) => path.endsWith('.tex'))))
const canVerify = computed(() => props.turn.status === 'completed' && changedManuscript.value && !link.value)

async function refresh(): Promise<void> {
  try {
    await write.loadReviewJobs()
    failure.value = null
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

async function verify(): Promise<void> {
  failure.value = null
  try {
    await write.verify(props.turn.turn_id, program.value)
    await refresh()
  } catch (cause) {
    failure.value = cause instanceof Error ? cause.message : String(cause)
  }
}

watch(link, () => {
  if (timer) clearInterval(timer)
  if (link.value && !revised.value?.decisions.length) timer = setInterval(() => void refresh(), 5000)
}, { immediate: true })
watch(() => revised.value?.decisions.length, (count) => {
  if (count && timer) { clearInterval(timer); timer = null }
})
onMounted(() => void refresh())
onBeforeUnmount(() => timer && clearInterval(timer))
</script>

<template>
  <section class="verification">
    <div class="head"><div><h2>Verification</h2><p>Run Review again on the edited manuscript, then compare criteria shared by both runs.</p></div><PBadge v-if="link" tone="ok">Review linked</PBadge></div>
    <p v-if="failure" class="error" role="alert">{{ failure }}</p>
    <div v-if="canVerify" class="start"><div><strong>Review the revision</strong><p>This starts a new Review run and uses model inference.</p></div><div class="actions"><select v-model="program" class="pn-input" aria-label="Verification program"><option value="self_check">Self check</option><option value="advisor_feedback">Advisor feedback</option></select><PButton variant="primary" icon="play" :loading="write.busy" @click="verify">Start verification</PButton></div></div>
    <PEmpty v-else-if="!link && turn.status !== 'completed'" title="Complete the turn first" icon="history">Verification is available after Agent finishes editing.</PEmpty>
    <PEmpty v-else-if="!link" title="No changed manuscript" icon="document">A verification run needs a completed turn with manuscript changes.</PEmpty>
    <template v-else>
      <div class="links"><div><small>Origin run</small><RouterLink v-if="origin" :to="{ name: 'review-job', params: { jobId: origin.job_id } }">{{ origin.title }}</RouterLink><span v-else>{{ session.origin_review_run_id || 'No linked Review run' }}</span></div><div><small>New run</small><RouterLink v-if="revised" :to="{ name: 'review-job', params: { jobId: revised.job_id } }">{{ revised.title }}</RouterLink><span v-else>{{ link.review_run_id }}</span></div><PStatus :status="revised?.run_status ?? 'queued'" /></div>
      <div class="score-head"><h3>Matching criteria</h3><PButton size="sm" icon="refresh" @click="refresh">Refresh</PButton></div>
      <PEmpty v-if="revised?.run_status === 'failed' || revised?.run_status === 'cancelled'" title="Verification run did not finish" tone="bad" icon="alert">Open the new Review job to see its failure details.</PEmpty>
      <PEmpty v-else-if="!session.origin_review_run_id" title="No origin Review run" icon="info">This session began with an author task, so there is no earlier score to compare.</PEmpty>
      <PEmpty v-else-if="!scores.length" title="Scores are not ready" icon="history">Both Review jobs need decisions on the same criteria. Refresh after the new report is ready.</PEmpty>
      <div v-else class="pn-scroll-x"><table class="pn-table"><thead><tr><th>Criterion</th><th>Origin</th><th>After revision</th></tr></thead><tbody><tr v-for="row in scores" :key="row.criterionId"><td>{{ row.title }}</td><td><PScoreCell :value="row.before" :title="`${row.title} before revision`" /></td><td><PScoreCell :value="row.after" :title="`${row.title} after revision`" /></td></tr></tbody></table></div>
    </template>
  </section>
</template>

<style scoped>
.verification { display: flex; flex-direction: column; gap: 16px; }
.head, .score-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; border-bottom: 2px solid var(--pn-text); padding-bottom: 8px; }
.head h2, .score-head h3 { font-size: var(--pn-text-lg); }
.head p { color: var(--pn-text-faint); font-size: var(--pn-text-sm); margin-top: 3px; }
.start { display: flex; justify-content: space-between; align-items: center; gap: 18px; padding: 18px; background: var(--pn-surface); border: 1px solid var(--pn-border); flex-wrap: wrap; }
.start p { color: var(--pn-text-muted); font-size: var(--pn-text-sm); margin-top: 4px; }
.actions { display: flex; flex-wrap: wrap; gap: 8px; }
.actions select { width: auto; }
.links { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto; gap: 14px; align-items: center; padding: 16px; border: 1px solid var(--pn-border); background: var(--pn-surface); }
.links div { display: flex; flex-direction: column; min-width: 0; }
.links small { text-transform: uppercase; font: 500 var(--pn-text-xs) var(--pn-font-mono); color: var(--pn-text-faint); }
.links a, .links span { overflow-wrap: anywhere; }
.score-head { border-bottom: 1px solid var(--pn-border); }
.error { color: var(--pn-danger); }
@media (max-width: 650px) { .links { grid-template-columns: 1fr; } }
</style>
