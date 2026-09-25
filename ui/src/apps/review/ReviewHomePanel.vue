<script setup lang="ts">
// The review app's panel on the kernel home page: the one primary action,
// recent reviews with their decisions, and the programs to start from.
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PScoreCell from '../../kernel/ui/PScoreCell.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import { formatWhen } from '../../kernel/ui/status'
import { jobStatus, roleLabel } from './format'
import { useReviewStore } from './store'

const review = useReviewStore()
const router = useRouter()
const recent = computed(() => review.jobs.slice(0, 6))
const programName = (id: string) => review.programs.find((p) => p.programId === id)?.name ?? id

onMounted(() => {
  void review.loadJobs()
  void review.loadPrograms()
})
</script>

<template>
  <section class="panel" aria-labelledby="rev-h">
    <div class="top">
      <div class="col">
        <h1 id="rev-h">Reviews</h1>
        <p class="pn-muted">A panel reads the work against the program's criteria, argues over evidence, and reports with every claim traced to the source.</p>
      </div>
      <PButton variant="primary" size="lg" icon="plus" :to="{ name: 'review-new' }">New review</PButton>
    </div>

    <div>
      <div class="sub">
        <h2>Recent</h2>
        <RouterLink :to="{ name: 'review-list' }">All reviews</RouterLink>
      </div>
      <PSkeleton v-if="review.loading && !review.jobs.length" :lines="4" />
      <PEmpty v-else-if="!review.jobs.length" title="No reviews yet" icon="document">
        Upload a paper, thesis, proposal, report or assignment and choose a program to review it under.
      </PEmpty>
      <ul v-else class="jobs">
        <li v-for="j in recent" :key="j.jobId" class="job" @click="router.push({ name: 'review-job', params: { jobId: j.jobId } })">
          <div class="title">
            <RouterLink :to="{ name: 'review-job', params: { jobId: j.jobId } }">{{ j.title }}</RouterLink>
            <span class="pn-faint">{{ programName(j.programId) }} · {{ roleLabel(j.role) }}</span>
          </div>
          <div class="cells" :aria-label="j.decisions.length ? 'Decisions' : undefined">
            <PScoreCell v-for="d in j.decisions" :key="d.criterionId" :value="d.value" size="sm" :title="d.title" />
          </div>
          <span class="label">{{ j.decisions[0]?.label ?? '' }}</span>
          <PStatus class="status" :status="jobStatus(j).status" :label="jobStatus(j).label" />
          <span class="when pn-faint">{{ formatWhen(j.createdAt) }}</span>
        </li>
      </ul>
    </div>

    <div>
      <div class="sub">
        <h2>Programs</h2>
        <RouterLink :to="{ name: 'review-programs' }">Manage programs</RouterLink>
      </div>
      <div class="programs">
        <RouterLink v-for="p in review.programs" :key="p.programId" :to="{ name: 'review-program', params: { programId: p.programId } }" class="prog">
          <span class="name">{{ p.name }}</span>
          <span class="pn-faint">{{ p.criteria }} criteria · {{ p.panel }} seats</span>
          <span class="tags">
            <span class="tag">{{ p.confidentiality === 'confidential' ? 'Local models only' : 'Cloud allowed' }}</span>
            <span v-if="p.source === 'built_in'" class="tag">Built in</span>
          </span>
        </RouterLink>
      </div>
    </div>
  </section>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
  gap: 28px;
}

.top {
  display: flex;
  gap: 24px;
  align-items: flex-end;
  flex-wrap: wrap;
}

.col {
  flex: 1;
  min-width: min(100%, 360px);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

h1 {
  font-size: var(--pn-text-2xl);
  letter-spacing: -0.03em;
}

.sub {
  display: flex;
  align-items: baseline;
  gap: 12px;
  padding-bottom: 8px;
  border-bottom: 2px solid var(--pn-text);
}

.sub h2 {
  font-size: var(--pn-text-lg);
  flex: 1;
}

.sub a {
  font-size: var(--pn-text-sm);
}

.jobs {
  list-style: none;
  margin: 0;
  padding: 0;
}

.job {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto 130px 160px 90px;
  gap: 16px;
  align-items: center;
  padding: 12px 0;
  border-bottom: 1px solid var(--pn-border);
  cursor: pointer;
}

.job:hover {
  background: var(--pn-surface-muted);
}

.title {
  display: flex;
  flex-direction: column;
  min-width: 0;
  font-size: var(--pn-text-sm);
}

.title a {
  color: var(--pn-text);
  font-weight: 500;
  font-size: var(--pn-text-md);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cells {
  display: flex;
  gap: 2px;
}

.label {
  font-weight: 500;
}

.when {
  text-align: right;
  font-size: var(--pn-text-sm);
}

.programs {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
  border-left: 1px solid var(--pn-border);
}

.prog {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 12px 14px;
  border-right: 1px solid var(--pn-border);
  border-bottom: 1px solid var(--pn-border);
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
}

.prog:hover {
  background: var(--pn-surface-muted);
  text-decoration: none;
}

.name {
  font-weight: 600;
  font-size: var(--pn-text-md);
}

.tags {
  display: flex;
  gap: 6px;
  margin-top: 6px;
}

.tag {
  font-size: var(--pn-text-xs);
  border: 1px solid var(--pn-border);
  padding: 1px 6px;
  color: var(--pn-text-muted);
}

@media (max-width: 760px) {
  .job {
    grid-template-columns: minmax(0, 1fr) auto;
    row-gap: 6px;
  }

  .label,
  .when {
    display: none;
  }
}
</style>
