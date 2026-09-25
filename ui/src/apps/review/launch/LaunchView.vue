<script setup lang="ts">
// Start a review: the submission (one or several files, one review each), the
// program, your role, and the panel it will run on. Venue programs used by a
// reviewer, or on cloud models, need the P-04 acknowledgment first.
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import type { SourceInfo } from '../../../kernel/source/adapters'
import SourceUpload from '../../../kernel/source/SourceUpload.vue'
import { useRunsStore } from '../../../kernel/stores/runs'
import { useSourcesStore } from '../../../kernel/stores/sources'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PButton from '../../../kernel/ui/PButton.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import { formatDuration, formatWhen } from '../../../kernel/ui/status'
import { needsPolicyAck, ROLES, type Casting, type JobRole, type PolicyAck, type PolicyWarning } from '../api'
import { kindLabel } from '../format'
import { useReviewStore } from '../store'
import CastingPreview from './CastingPreview.vue'
import PolicyAckDialog from './PolicyAckDialog.vue'

const review = useReviewStore()
const sources = useSourcesStore()
const runs = useRunsStore()
const toasts = useToastsStore()
const router = useRouter()
const route = useRoute()

const sourceIds = ref<string[]>([])
const programId = ref(typeof route.query.program === 'string' ? route.query.program : '')
const role = ref<JobRole>('author')
const title = ref('')
const filter = ref('')
const casting = shallowRef<Casting | null>(null)
const castingError = ref<string | null>(null)
const castingLoading = ref(false)
const warning = shallowRef<PolicyWarning | null>(null)
const launching = ref(false)
const failure = ref<string | null>(null)

const library = computed(() =>
  sources.items.filter((s) => s.status === 'ready' && (!filter.value || s.title.toLowerCase().includes(filter.value.toLowerCase()))),
)
const chosen = computed(() => sources.items.filter((s) => sourceIds.value.includes(s.sourceId)))
const program = computed(() => review.programs.find((p) => p.programId === programId.value) ?? null)
const ack = computed(() => needsPolicyAck(program.value, role.value, casting.value))
const blocked = computed(() => casting.value?.confidentiality === 'confidential' && casting.value.seats.some((s) => s.locality === 'cloud'))
const canLaunch = computed(() => sourceIds.value.length > 0 && !!casting.value && !blocked.value && !launching.value)

// Estimate from finished review runs on this server, not from a model.
const estimate = computed(() => {
  const secs = runs.items
    .filter((r) => r.app === 'review' && r.status === 'completed')
    .map((r) => Number(r.usage.wall_seconds))
    .filter((s) => Number.isFinite(s) && s > 0)
  if (!secs.length) return null
  secs.sort((a, b) => a - b)
  return { median: secs[Math.floor(secs.length / 2)]!, n: secs.length }
})

onMounted(() => {
  void sources.load()
  void review.loadPrograms()
  if (runs.status === 'idle') void runs.load({})
})

watch(
  programId,
  async (id) => {
    casting.value = null
    castingError.value = null
    if (!id) return
    castingLoading.value = true
    try {
      casting.value = await review.casting(id)
    } catch (cause) {
      castingError.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
    } finally {
      castingLoading.value = false
    }
  },
  { immediate: true },
)

function uploaded(source: SourceInfo): void {
  sourceIds.value = [...sourceIds.value, source.sourceId]
}

async function start(): Promise<void> {
  if (!canLaunch.value) return
  if (ack.value.needed) {
    warning.value = await review.policyWarning()
    return
  }
  await launch()
}

async function launch(policyAck?: PolicyAck): Promise<void> {
  warning.value = null
  launching.value = true
  failure.value = null
  try {
    const ids = [...sourceIds.value]
    const single = ids.length === 1
    const jobs = []
    for (const id of ids) {
      jobs.push(await review.launch({ sourceIds: [id], programId: programId.value, role: role.value, title: single ? title.value.trim() || undefined : undefined, policyAck }))
    }
    if (single) await router.push({ name: 'review-job', params: { jobId: jobs[0]!.jobId } })
    else {
      toasts.push(`Started ${jobs.length} reviews`, 'ok')
      await router.push({ name: 'review-list' })
    }
  } catch (cause) {
    failure.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    launching.value = false
  }
}
</script>

<template>
  <PPage title="New review" :crumbs="[{ label: 'Reviews', to: '/review' }]">
    <div class="launch">
      <div class="steps">
        <section class="step">
          <h2><span class="n">1</span>Submission</h2>
          <SourceUpload @ready="uploaded" />
          <div v-if="sources.items.length" class="library">
            <div class="lib-head">
              <span class="pn-label">Already uploaded</span>
              <input v-model="filter" class="pn-input lib-filter" type="search" placeholder="Filter" aria-label="Filter uploaded sources" />
            </div>
            <label v-for="s in library.slice(0, 8)" :key="s.sourceId" :class="['pn-choice', 'src', { 'is-selected': sourceIds.includes(s.sourceId) }]">
              <input v-model="sourceIds" type="checkbox" :value="s.sourceId" />
              <span class="src-t">{{ s.title }}</span>
              <span class="pn-faint">{{ s.kind || s.mime }} · {{ formatWhen(s.createdAt) }}</span>
            </label>
          </div>
          <p class="pn-faint note">Choose several files to start one review for each. Compliance checks (page limit, anonymity, required sections) arrive with slice S3.05.</p>
        </section>

        <section class="step">
          <h2><span class="n">2</span>Program</h2>
          <div class="programs">
            <label v-for="p in review.programs" :key="p.programId" :class="['pn-choice', { 'is-selected': programId === p.programId }]">
              <input v-model="programId" type="radio" :value="p.programId" name="program" />
              <span class="col">
                <b>{{ p.name }}</b>
                <span class="pn-faint">{{ kindLabel(p.kind) }} · {{ p.criteria }} criteria · {{ p.panel }} seats · {{ p.confidentiality === 'confidential' ? 'local only' : 'cloud allowed' }}</span>
              </span>
            </label>
          </div>
        </section>

        <section class="step">
          <h2><span class="n">3</span>Your role</h2>
          <div class="roles">
            <label v-for="r in ROLES" :key="r.id" :class="['pn-choice', { 'is-selected': role === r.id }]">
              <input v-model="role" type="radio" :value="r.id" name="role" />
              <span class="col"><b>{{ r.label }}</b><span class="pn-faint">{{ r.hint }}</span></span>
            </label>
          </div>
        </section>

        <section class="step">
          <h2><span class="n">4</span>Panel</h2>
          <p v-if="!programId" class="pn-faint">Choose a program to see who will review and on which models.</p>
          <CastingPreview v-else :casting="casting" :error="castingError" :loading="castingLoading" />
        </section>
      </div>

      <aside class="summary">
        <div class="card">
          <span class="pn-label">Summary</span>
          <label v-if="chosen.length === 1" class="f">
            <span>Title</span>
            <input v-model="title" class="pn-input" :placeholder="chosen[0]!.title" />
          </label>
          <dl>
            <dt>Submission</dt>
            <dd>{{ chosen.length === 0 ? 'None chosen' : chosen.length === 1 ? chosen[0]!.title : `${chosen.length} files, one review each` }}</dd>
            <dt>Program</dt>
            <dd>{{ program?.name ?? 'None chosen' }}</dd>
            <dt>Role</dt>
            <dd>{{ ROLES.find((r) => r.id === role)?.label }}</dd>
            <dt>Time</dt>
            <dd v-if="estimate">About {{ formatDuration(estimate.median) }} each, the median of {{ estimate.n }} finished {{ estimate.n === 1 ? 'review' : 'reviews' }} here</dd>
            <dd v-else class="pn-faint">No finished review yet to estimate from</dd>
          </dl>
          <p v-if="ack.needed" class="ack pn-muted">You will confirm the venue-policy notice before the review starts.</p>
          <p v-if="failure" class="fail" role="alert">{{ failure }}</p>
          <PButton variant="primary" size="lg" icon="play" :disabled="!canLaunch" :loading="launching" @click="start">
            {{ chosen.length > 1 ? `Start ${chosen.length} reviews` : 'Start review' }}
          </PButton>
        </div>
      </aside>
    </div>
    <PolicyAckDialog v-if="warning" :warning="warning" :cloud="ack.cloud" @confirm="launch" @cancel="warning = null" />
  </PPage>
</template>

<style scoped>
.launch {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 40px;
  align-items: start;
}

.steps {
  display: flex;
  flex-direction: column;
  gap: 36px;
  min-width: 0;
}

.step {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

h2 {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--pn-text-lg);
  padding-bottom: 8px;
  border-bottom: 2px solid var(--pn-text);
}

.n {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  background: var(--pn-text);
  color: var(--pn-on-strong);
  font: 600 var(--pn-text-xs) var(--pn-font-mono);
}

.library {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.lib-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 6px 0 2px;
}

.lib-filter {
  width: 180px;
  margin-left: auto;
}

.src {
  align-items: center;
  padding: 12px 16px;
  font-size: var(--pn-text-sm);
}

.src-t {
  flex: 1;
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.note {
  font-size: var(--pn-text-sm);
}

.programs,
.roles {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 12px;
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--pn-text-sm);
}

.col b {
  font-size: var(--pn-text-md);
}

.summary {
  position: sticky;
  top: 16px;
}

.card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 24px;
  border: 1px solid var(--pn-border-strong);
  background: var(--pn-surface);
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

dl {
  margin: 0;
  display: grid;
  grid-template-columns: 90px minmax(0, 1fr);
  gap: 6px 10px;
  font-size: var(--pn-text-sm);
}

dt {
  color: var(--pn-text-faint);
}

dd {
  margin: 0;
}

.ack,
.fail {
  font-size: var(--pn-text-sm);
}

.fail {
  color: var(--pn-danger);
}

@media (max-width: 1000px) {
  .launch {
    grid-template-columns: minmax(0, 1fr);
  }

  .summary {
    position: static;
  }
}
</style>
