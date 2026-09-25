<script setup lang="ts">
// Review jobs, newest first as the server returns them.
import '../../kernel/run/run.css'
import { onMounted } from 'vue'
import { formatTime, statusLabel, statusTone } from '../../kernel/run/display'
import { useReviewStore } from './store'

const review = useReviewStore()
onMounted(() => void review.loadJobs())
</script>

<template>
  <section class="review-home">
    <header class="head">
      <h1>Reviews</h1>
      <RouterLink :to="{ name: 'review-new' }" class="pn-btn" data-variant="primary">New review</RouterLink>
    </header>
    <p v-if="review.error" class="pn-error">Could not load reviews: {{ review.error.message }}</p>
    <p v-else-if="!review.loading && review.jobs.length === 0" class="pn-muted">No reviews yet.</p>
    <table v-if="review.jobs.length > 0">
      <thead>
        <tr><th>Title</th><th>Program</th><th>Role</th><th>Deliberation</th><th>Report</th><th>Created</th></tr>
      </thead>
      <tbody>
        <tr v-for="j in review.jobs" :key="j.jobId">
          <td><RouterLink :to="{ name: 'review-job', params: { jobId: j.jobId } }">{{ j.title }}</RouterLink></td>
          <td>{{ j.programId }}</td>
          <td>{{ j.role }}</td>
          <td><span class="pn-badge" :data-tone="statusTone(j.runStatus)">{{ statusLabel(j.runStatus) }}</span></td>
          <td>{{ j.report ? `${j.report.status}, rev ${j.report.revision}` : j.reportError ? 'failed' : 'not yet' }}</td>
          <td>{{ formatTime(j.createdAt) }}</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<style scoped>
.review-home {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.head a {
  text-decoration: none;
}

h1 {
  font-size: 20px;
}

table {
  width: 100%;
  border-collapse: collapse;
  background: var(--pn-surface);
  border: 1px solid var(--pn-border);
  font-size: 13px;
}

th,
td {
  text-align: left;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
}

th {
  color: var(--pn-text-muted);
  font-weight: 600;
}
</style>
